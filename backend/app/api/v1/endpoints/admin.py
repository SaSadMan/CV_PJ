import logging
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate
from app.schemas.model_version import ModelVersionResponse, ModelVersionCreate
from app.schemas.training_dataset import (
    ExternalDatasetImport,
    TrainingDatasetCreate,
    TrainingDatasetResponse,
    TrainingPipelineRequest,
    TrainingTriggerRequest,
)
from app.db.models.task import Task
from app.db.models.task_photo import TaskPhoto
from app.db.models.model_version import ModelVersion
from app.db.models.training_dataset import TrainingDataset
from app.db.session import get_db
from app.core.security import get_current_user
from app.core.config import settings
from app.services.dataset_builder import build_yolo_dataset
from app.worker.tasks.auto_annotate import auto_annotate_photo
from app.worker.tasks.trigger_training import trigger_training
from app.worker.tasks.orchestrate_training import orchestrate_training_pipeline

logger = logging.getLogger(__name__)

router = APIRouter()

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "./data/uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _require_admin(current_user: dict) -> None:
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )


def _normalize_dataset_yaml_for_inference(yaml_path: str) -> str:
    """Convert a dataset YAML path from backend format to inference container format.

    Backend builds datasets at ./data/datasets/<name>/data.yaml.
    In the inference container, ./data/datasets is mounted at /app/datasets.
    YOLO resolves relative paths in data.yaml relative to the yaml's directory,
    so we pass the absolute path inside the inference container:
      /app/datasets/<name>/data.yaml
    """
    p = Path(yaml_path)
    # Various possible input formats:
    #   ./data/datasets/dataset-v1/data.yaml
    #   data/datasets/dataset-v1/data.yaml
    #   /app/data/datasets/dataset-v1/data.yaml
    # Extract the dataset name (parent of data.yaml)
    if p.name == "data.yaml":
        dataset_name = p.parent.name
        return f"/app/datasets/{dataset_name}/data.yaml"
    # If already looks like an inference path, return as-is
    if str(p).startswith("/app/datasets/"):
        return str(p)
    # Fallback: return original
    return yaml_path


# ---------------------------------------------------------------------------
# Photo upload with auto-annotation and task splitting
# ---------------------------------------------------------------------------

@router.post("/upload-photos", status_code=status.HTTP_201_CREATED)
async def upload_photos(
    task_title: str = Form(...),
    model_name: str | None = Form(None),
    task_size: int = Form(200),
    description: str | None = Form(None),
    skip_auto_annotation: bool = Form(False),
    class_names: str = Form('[]'),
    files: list[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Админ загружает фотографии.

    Поток:
    1. Файлы сохраняются в ./data/uploads/<batch_id>/
    2. Создаётся задача со статусом auto_annotating (или available если нет модели или skip_auto_annotation=True)
    3. Фотографии привязываются к задаче через TaskPhoto
    4. Запускается Celery-задача авто-разметки для каждого фото
    """
    _require_admin(current_user)

    import json as _json
    try:
        class_names_list = _json.loads(class_names)
    except Exception:
        class_names_list = []

    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    # Создаём директорию для батча
    batch_id = uuid.uuid4().hex[:12]
    batch_dir = UPLOAD_DIR / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)

    # Сохраняем файлы
    saved_paths = []
    for f in files:
        if not f.filename or not f.filename.lower().endswith((".jpg", ".jpeg", ".png", ".bmp", ".webp")):
            continue
        ext = os.path.splitext(f.filename)[1]
        unique_name = f"{uuid.uuid4().hex[:8]}{ext}"
        file_path = batch_dir / unique_name
        content = await f.read()
        file_path.write_bytes(content)
        # Путь видимый из inference-контейнера (монтирован как /app/data)
        inference_path = "/app/data/uploads/" + batch_id + "/" + unique_name
        saved_paths.append({
            "original_name": f.filename,
            "file_path": str(file_path),
            "inference_path": inference_path,
        })

    if not saved_paths:
        raise HTTPException(status_code=400, detail="No valid image files found")

    # Ищем активную модель для авто-разметки
    active_model = None
    if model_name:
        result = await db.execute(
            select(ModelVersion).where(ModelVersion.name == model_name, ModelVersion.is_active == True)
        )
        active_model = result.scalars().first()
    else:
        result = await db.execute(
            select(ModelVersion).where(ModelVersion.is_active == True).order_by(ModelVersion.created_at.desc())
        )
        active_model = result.scalars().first()

    # Разбиваем на под-задачи по task_size фото
    tasks_created = []
    for i in range(0, len(saved_paths), task_size):
        chunk = saved_paths[i : i + task_size]
        should_auto_annotate = active_model is not None and not skip_auto_annotation
        task = Task(
            title=f"{task_title} (batch {batch_id[:6]}, part {len(tasks_created) + 1})",
            description=description,
            status="auto_annotating" if should_auto_annotate else "available",
            task_size=len(chunk),
            model_version_id=active_model.id if active_model else None,
            class_names=class_names_list if class_names_list else None,
        )
        db.add(task)
        await db.flush()

        for photo_info in chunk:
            photo = TaskPhoto(
                task_id=task.id,
                file_path=photo_info["file_path"],
                original_name=photo_info["original_name"],
            )
            db.add(photo)
            photo_info["photo_obj"] = photo

        tasks_created.append(task.id)

    await db.commit()

    # Запускаем авто-разметку параллельно для всех фото
    should_auto_annotate = active_model is not None and not skip_auto_annotation
    if should_auto_annotate:
        for photo_info in saved_paths:
            photo_obj = photo_info.get("photo_obj")
            if photo_obj:
                auto_annotate_photo.delay(
                    photo_obj.id, photo_info["inference_path"], active_model.name
                )

        logger.info(
            "Dispatched auto-annotation for %d photos, model=%s",
            len(saved_paths), active_model.name,
        )

    return {
        "task_ids": tasks_created,
        "total_photos": len(saved_paths),
        "num_tasks": len(tasks_created),
        "model_used": active_model.name if active_model else None,
        "batch_id": batch_id,
    }


# ---------------------------------------------------------------------------
# Task management
# ---------------------------------------------------------------------------

@router.get("/tasks", response_model=list[TaskResponse])
async def list_tasks(
    status_filter: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> list[TaskResponse]:
    """Вернуть все задачи с опциональным фильтром по статусу (admin only)."""
    _require_admin(current_user)

    query = select(Task)
    if status_filter:
        query = query.where(Task.status == status_filter)
    query = query.order_by(Task.created_at.desc())

    result = await db.execute(query)
    tasks = result.scalars().all()
    return [TaskResponse.model_validate(t) for t in tasks]


@router.post("/tasks/", status_code=status.HTTP_201_CREATED, response_model=TaskResponse)
async def create_task(
    task_in: TaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> TaskResponse:
    """Создать задачу вручную (admin only)."""
    _require_admin(current_user)

    task = Task(
        title=task_in.title,
        image_path=task_in.image_path,
        description=task_in.description,
        model_version_id=task_in.model_version_id,
        class_names=task_in.class_names,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return TaskResponse.model_validate(task)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: int,
    updates: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> TaskResponse:
    """Обновить статус или назначить эксперта (admin only)."""
    _require_admin(current_user)

    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalars().first()
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    if updates.status:
        task.status = updates.status
    if updates.assigned_to is not None:
        task.assigned_to = updates.assigned_to

    await db.commit()
    await db.refresh(task)
    return TaskResponse.model_validate(task)


# ---------------------------------------------------------------------------
# Model management
# ---------------------------------------------------------------------------

@router.get("/models", response_model=list[ModelVersionResponse])
async def list_models(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> list[ModelVersionResponse]:
    """Список всех версий моделей (admin only)."""
    _require_admin(current_user)

    result = await db.execute(
        select(ModelVersion).order_by(ModelVersion.created_at.desc())
    )
    models = result.scalars().all()
    return [ModelVersionResponse.model_validate(m) for m in models]


@router.post("/models/", status_code=status.HTTP_201_CREATED, response_model=ModelVersionResponse)
async def register_model(
    model_in: ModelVersionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> ModelVersionResponse:
    """Зарегистрировать новую модель в системе (admin only)."""
    _require_admin(current_user)

    # Проверяем, не занята ли уже такая модель
    result = await db.execute(select(ModelVersion).where(ModelVersion.name == model_in.name))
    if result.scalars().first():
        raise HTTPException(status_code=409, detail=f"Model '{model_in.name}' already exists")

    # Если эта модель активная — деактивируем остальные
    if model_in.metrics is None:
        model_in.metrics = {}

    model = ModelVersion(
        name=model_in.name,
        weights_path=model_in.weights_path,
        source_model=model_in.source_model,
        metrics=model_in.metrics,
        is_active=model_in.metrics is not None,
        status="ready",
    )
    db.add(model)

    if model.is_active:
        await db.execute(update(ModelVersion).where(ModelVersion.is_active == True).values(is_active=False))

    await db.commit()
    await db.refresh(model)
    return ModelVersionResponse.model_validate(model)



@router.post("/train", status_code=status.HTTP_202_ACCEPTED)
async def trigger_model_training(
    source_model: str = Form(...),
    new_model_name: str = Form(...),
    dataset_yaml: str = Form(...),
    epochs: int = Form(20),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Запустить дообучение модели (admin only).

    Админ выбирает исходную модель, указывает датасет (с поправками экспертов),
    и Celery отправляет запрос в inference-сервис.
    """
    _require_admin(current_user)

    # Проверяем что исходная модель существует
    result = await db.execute(select(ModelVersion).where(ModelVersion.name == source_model))
    source = result.scalars().first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source model '{source_model}' not found")

    # Регистрируем новую версию как "training"
    exists = await db.execute(select(ModelVersion).where(ModelVersion.name == new_model_name))
    if exists.scalars().first():
        raise HTTPException(status_code=409, detail=f"Model '{new_model_name}' already exists")

    new_model = ModelVersion(
        name=new_model_name,
        weights_path=f"/app/models/{new_model_name}/best.pt",
        source_model=source_model,
        status="training",
        is_active=False,
    )
    db.add(new_model)
    await db.commit()

    # Normalize dataset_yaml path for the inference container.
    # Backend builds datasets at ./data/datasets/<name>/data.yaml,
    # which is mounted at /app/datasets in the inference container.
    normalized_yaml = _normalize_dataset_yaml_for_inference(dataset_yaml)

    # Отправляем на обучение
    trigger_training.delay(source_model, new_model_name, normalized_yaml, epochs)

    return {
        "status": "training_started",
        "new_model_name": new_model_name,
        "source_model": source_model,
        "epochs": epochs,
    }


# ---------------------------------------------------------------------------
# Dataset building (collect expert-annotated tasks into YOLO format)
# ---------------------------------------------------------------------------

@router.post("/dataset/build", status_code=status.HTTP_200_OK)
async def build_dataset(
    dataset_name: str = Form(...),
    class_names: str = Form(...),
    task_ids: str = Form(None),
    split: float = Form(0.9),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Собрать датасет в формате YOLO из задач с аннотациями экспертов.

    Parameters:
      dataset_name: имя датасета (папка в ./data/datasets/)
      class_names: JSON-массив строк, например '["oil_spill", "pipeline"]'
      task_ids: опционально, JSON-массив ID задач, если None — все completed/annotated
      split: доля train (остальное val), по умолчанию 0.9
    """
    _require_admin(current_user)

    import json as _json

    try:
        class_names_list = _json.loads(class_names)
    except Exception:
        raise HTTPException(status_code=400, detail="class_names must be valid JSON array")

    if not isinstance(class_names_list, list) or not class_names_list:
        raise HTTPException(status_code=400, detail="class_names must be a non-empty list")

    # Собираем задачи
    task_query = select(Task).where(
        Task.status.in_(["completed", "annotated"])
    )
    if task_ids:
        try:
            ids = _json.loads(task_ids)
        except Exception:
            raise HTTPException(status_code=400, detail="task_ids must be valid JSON array")
        task_query = task_query.where(Task.id.in_(ids))

    result = await db.execute(task_query)
    tasks = result.scalars().all()
    if not tasks:
        raise HTTPException(status_code=400, detail="No completed/annotated tasks found")

    # Собираем все фото с детекциями из выбранных задач
    # Ищем фото, где есть auto_detections ИЛИ expert_detections
    all_photos = []
    for task in tasks:
        photos_result = await db.execute(
            select(TaskPhoto)
            .where(TaskPhoto.task_id == task.id)
            .where(
                (TaskPhoto.auto_detections.isnot(None)) |
                (TaskPhoto.expert_detections.isnot(None))
            )
            .order_by(TaskPhoto.id)
        )
        for photo in photos_result.scalars().all():
            all_photos.append({
                "id": photo.id,
                "file_path": photo.file_path,
                "original_name": photo.original_name,
                "auto_detections": photo.auto_detections,
                "expert_detections": photo.expert_detections,
            })

    if not all_photos:
        raise HTTPException(
            status_code=400,
            detail="No photos with detections found in selected tasks",
        )

    # Генерируем датасет
    datasets_dir = Path(os.getenv("DATASETS_DIR", "./data/datasets"))
    datasets_dir.mkdir(parents=True, exist_ok=True)

    try:
        dataset_info = build_yolo_dataset(
            photos=all_photos,
            dataset_name=dataset_name,
            output_dir=datasets_dir,
            class_names=class_names_list,
            split=split,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Failed to build dataset %s", dataset_name)
        raise HTTPException(status_code=500, detail=f"Dataset build failed: {e}")

    return {
        "status": "dataset_built",
        "dataset_name": dataset_name,
        "dataset_yaml_path": dataset_info["dataset_yaml_path"],
        "total_images": dataset_info["total_images"],
        "train_count": dataset_info["train_count"],
        "val_count": dataset_info["val_count"],
        "class_names": class_names_list,
    }


# ---------------------------------------------------------------------------
# Training dataset management
# ---------------------------------------------------------------------------

@router.get("/datasets", response_model=list[TrainingDatasetResponse])
async def list_training_datasets(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> list[TrainingDatasetResponse]:
    """List all training datasets (admin only)."""
    _require_admin(current_user)

    result = await db.execute(
        select(TrainingDataset).order_by(TrainingDataset.created_at.desc())
    )
    datasets = result.scalars().all()
    return [TrainingDatasetResponse.model_validate(d) for d in datasets]


@router.post("/datasets/import", status_code=status.HTTP_201_CREATED, response_model=TrainingDatasetResponse)
async def import_external_dataset(
    dataset_in: ExternalDatasetImport,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> TrainingDatasetResponse:
    """
    Import an external dataset (e.g., downloaded from Roboflow).

    The admin provides paths to the dataset root and data.yaml file.
    The dataset must be accessible from the inference container.
    """
    _require_admin(current_user)

    ds = TrainingDataset(
        name=dataset_in.name,
        mode="external",
        dataset_path=dataset_in.dataset_path,
        yaml_path=dataset_in.yaml_path,
        class_names=dataset_in.class_names,
        total_images=dataset_in.total_images,
        ready=True,
    )
    db.add(ds)
    await db.commit()
    await db.refresh(ds)
    return TrainingDatasetResponse.model_validate(ds)


@router.post("/datasets/build", status_code=status.HTTP_201_CREATED, response_model=TrainingDatasetResponse)
async def build_training_dataset(
    dataset_in: TrainingDatasetCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> TrainingDatasetResponse:
    """
    Build a YOLO dataset from expert-annotated tasks and register it.

    Collects photos with auto_detections from completed/annotated tasks,
    generates data.yaml, and creates a TrainingDataset record.
    """
    _require_admin(current_user)

    # Gather tasks
    task_query = select(Task).where(
        Task.status.in_(["completed", "annotated"])
    )
    if dataset_in.task_ids:
        task_query = task_query.where(Task.id.in_(dataset_in.task_ids))

    result = await db.execute(task_query)
    tasks = result.scalars().all()
    if not tasks:
        raise HTTPException(status_code=400, detail="No completed/annotated tasks found")

    # Collect photos with detections (auto or expert)
    all_photos = []
    for task in tasks:
        photos_result = await db.execute(
            select(TaskPhoto)
            .where(TaskPhoto.task_id == task.id)
            .where(
                (TaskPhoto.auto_detections.isnot(None)) |
                (TaskPhoto.expert_detections.isnot(None))
            )
            .order_by(TaskPhoto.id)
        )
        for photo in photos_result.scalars().all():
            all_photos.append({
                "id": photo.id,
                "file_path": photo.file_path,
                "original_name": photo.original_name,
                "auto_detections": photo.auto_detections,
                "expert_detections": photo.expert_detections,
            })

    if not all_photos:
        raise HTTPException(
            status_code=400,
            detail="No photos with detections found in selected tasks",
        )

    # Generate YOLO dataset
    datasets_dir = Path(os.getenv("DATASETS_DIR", "./data/datasets"))
    datasets_dir.mkdir(parents=True, exist_ok=True)

    try:
        dataset_info = build_yolo_dataset(
            photos=all_photos,
            dataset_name=dataset_in.name,
            output_dir=datasets_dir,
            class_names=dataset_in.class_names,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Failed to build dataset %s", dataset_in.name)
        raise HTTPException(status_code=500, detail=f"Dataset build failed: {e}")

    ds = TrainingDataset(
        name=dataset_in.name,
        mode="expert",
        dataset_path=str(datasets_dir / dataset_in.name),
        yaml_path=dataset_info["dataset_yaml_path"],
        class_names=dataset_in.class_names,
        total_images=dataset_info["total_images"],
        train_count=dataset_info["train_count"],
        val_count=dataset_info["val_count"],
        ready=True,
        source_task_ids=[t.id for t in tasks],
        created_by=current_user.get("id"),
    )
    db.add(ds)
    await db.commit()
    await db.refresh(ds)
    return TrainingDatasetResponse.model_validate(ds)


@router.post("/datasets/{dataset_id}/train", status_code=status.HTTP_202_ACCEPTED)
async def trigger_training_from_dataset(
    dataset_id: int,
    req: TrainingTriggerRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Start training a new model version on an existing training dataset.

    Looks up the TrainingDataset by ID, validates readiness,
    registers a ModelVersion with status='training', and dispatches Celery task.
    """
    _require_admin(current_user)

    # Find dataset
    result = await db.execute(select(TrainingDataset).where(TrainingDataset.id == dataset_id))
    ds = result.scalars().first()
    if not ds:
        raise HTTPException(status_code=404, detail=f"Training dataset {dataset_id} not found")
    if not ds.ready:
        raise HTTPException(status_code=409, detail=f"Dataset '{ds.name}' is not ready for training")
    if not ds.yaml_path:
        raise HTTPException(status_code=400, detail=f"Dataset '{ds.name}' has no yaml_path")

    # Verify source model exists (only required for fine-tune)
    source_model_name = req.source_model
    if source_model_name:
        result = await db.execute(select(ModelVersion).where(ModelVersion.name == source_model_name))
        source = result.scalars().first()
        if not source:
            raise HTTPException(status_code=404, detail=f"Source model '{source_model_name}' not found")

    # Check model name not taken
    exists = await db.execute(select(ModelVersion).where(ModelVersion.name == req.new_model_name))
    if exists.scalars().first():
        raise HTTPException(status_code=409, detail=f"Model '{req.new_model_name}' already exists")

    # Register new model version
    new_model = ModelVersion(
        name=req.new_model_name,
        weights_path=f"/app/models/{req.new_model_name}/best.pt",
        source_model=source_model_name,
        training_dataset_id=ds.id,
        status="training",
        is_active=False,
    )
    db.add(new_model)
    await db.commit()

    # Dispatch training (source_model=None triggers fresh training)
    normalized_yaml = _normalize_dataset_yaml_for_inference(ds.yaml_path)
    trigger_training.delay(
        source_model_name, req.new_model_name, normalized_yaml, req.epochs
    )

    return {
        "status": "training_started",
        "dataset_name": ds.name,
        "new_model_name": req.new_model_name,
        "source_model": req.source_model,
        "epochs": req.epochs,
    }


# ---------------------------------------------------------------------------
# Training pipeline orchestrator
# ---------------------------------------------------------------------------

@router.post("/training-pipeline", status_code=status.HTTP_201_CREATED)
async def start_training_pipeline(
    req: TrainingPipelineRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Запустить полный конвейер обучения по конфигурации админа.

    Сценарии:
    1. has_annotations=True, is_new_model=True  → датасет → обучение с нуля
    2. has_annotations=True, is_new_model=False → датасет → fine-tune от source_model
    3. has_annotations=False, is_new_model=False → авто-аннотация → ручная разметка → датасет → fine-tune
    4. has_annotations=False, is_new_model=True  → ручная разметка → датасет → обучение с нуля
    """
    _require_admin(current_user)

    # Проверяем уникальность имени модели
    exists = await db.execute(
        select(ModelVersion).where(ModelVersion.name == req.model_name)
    )
    if exists.scalars().first():
        raise HTTPException(
            status_code=409, detail=f"Model '{req.model_name}' already exists"
        )

    # Если fine-tune — проверяем исходную модель
    source_model_name = None
    if not req.is_new_model:
        if not req.source_model:
            raise HTTPException(
                status_code=400,
                detail="source_model is required when is_new_model=False",
            )
        result = await db.execute(
            select(ModelVersion).where(ModelVersion.name == req.source_model)
        )
        if not result.scalars().first():
            raise HTTPException(
                status_code=404, detail=f"Source model '{req.source_model}' not found"
            )
        source_model_name = req.source_model

    # Определяем сценарий
    scenario = _determine_scenario(req.has_annotations, req.is_new_model)

    # Создаём запись TrainingDataset
    ds = TrainingDataset(
        name=f"{req.model_name}_dataset",
        mode="expert" if req.task_ids else "auto",
        class_names=req.class_names,
        model_name=req.model_name,
        source_model_name=source_model_name,
        train_split=req.train_split,
        test_split=req.test_split,
        val_split=req.val_split,
        epochs=req.epochs,
        image_size=req.image_size,
        frames_per_task=req.frames_per_task,
        source_task_ids=req.task_ids,
        status="pending",
        created_by=current_user.get("id"),
    )
    db.add(ds)
    await db.commit()
    await db.refresh(ds)

    # Диспатчим оркестратор конвейера
    orchestrate_training_pipeline.delay(
        dataset_id=ds.id,
        scenario=scenario,
        model_name=req.model_name,
        source_model=source_model_name,
        has_annotations=req.has_annotations,
        is_new_model=req.is_new_model,
        train_split=req.train_split,
        test_split=req.test_split,
        val_split=req.val_split,
        epochs=req.epochs,
        image_size=req.image_size,
        frames_per_task=req.frames_per_task,
        class_names=req.class_names,
        task_ids=req.task_ids,
    )

    return {
        "status": "pipeline_started",
        "dataset_id": ds.id,
        "scenario": scenario,
        "model_name": req.model_name,
        "source_model": source_model_name,
        "message": SCENARIO_MESSAGES[scenario],
    }


def _determine_scenario(has_annotations: bool, is_new_model: bool) -> str:
    scenarios = {
        (True, True): "direct_train_new",
        (True, False): "fine_tune",
        (False, False): "auto_annotate_then_fine_tune",
        (False, True): "manual_annotate_then_train",
    }
    return scenarios[(has_annotations, is_new_model)]


SCENARIO_MESSAGES = {
    "direct_train_new": "Разметка есть, новая модель → данные сразу на обучение с нуля",
    "fine_tune": "Разметка есть, существующая модель → fine-tune из весов source_model",
    "auto_annotate_then_fine_tune": "Разметки нет, существующая модель → преданнотация → ручная разметка → fine-tune",
    "manual_annotate_then_train": "Разметки нет, новая модель → ручная разметка → обучение",
}


# ---------------------------------------------------------------------------
# Helper endpoints for admin UI
# ---------------------------------------------------------------------------

@router.get("/model-names")
async def list_model_names(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Вернуть список существующих имён моделей для dropdown.

    Возвращает:
    - all_names: все имена моделей
    - active_names: имена активных моделей (подходят как source_model)
    """
    _require_admin(current_user)

    result = await db.execute(
        select(ModelVersion.name, ModelVersion.is_active, ModelVersion.status)
        .order_by(ModelVersion.created_at.desc())
    )
    rows = result.all()

    return {
        "all_names": [row.name for row in rows],
        "active_names": [row.name for row in rows if row.is_active and row.status == "ready"],
    }


@router.get("/datasets/{dataset_id}", response_model=TrainingDatasetResponse)
async def get_training_dataset(
    dataset_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> TrainingDatasetResponse:
    """Получить статус и конфигурацию тренировочного конвейера (admin only)."""
    _require_admin(current_user)

    result = await db.execute(select(TrainingDataset).where(TrainingDataset.id == dataset_id))
    ds = result.scalars().first()
    if not ds:
        raise HTTPException(status_code=404, detail=f"Training dataset {dataset_id} not found")

    return TrainingDatasetResponse.model_validate(ds)
