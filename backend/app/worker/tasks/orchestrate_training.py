"""Celery-задача: оркестратор конвейера обучения.

Координирует все 4 сценария:
1. direct_train_new — разметка есть, новая модель → датасет → обучение с нуля
2. fine_tune — разметка есть, старая модель → датасет → fine-tune
3. auto_annotate_then_fine_tune — нет разметки, старая модель → преданнотация → ручная разметка → fine-tune
4. manual_annotate_then_train — нет разметки, новая модель → ручная разметка → обучение
"""
import logging
import threading

from sqlalchemy import select, update as sa_update

from app.db.models.task_photo import TaskPhoto
from app.db.models.training_dataset import TrainingDataset
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


def _run_async(coro):
    """Run an async coroutine in a new thread with its own event loop.

    Celery fork pool workers may already have an event loop in the current
    thread — calling asyncio.run() directly raises RuntimeError. Running the
    coroutine in a dedicated thread avoids the conflict entirely.
    """
    result = []
    exc = []

    def _thread_target():
        try:
            result.append(__import__("asyncio").run(coro))
        except Exception as e:
            exc.append(e)

    t = threading.Thread(target=_thread_target, daemon=True)
    t.start()
    t.join(timeout=15)
    if exc:
        raise exc[0]
    return result[0]


async def _update_dataset_status_async(dataset_id: int, status: str) -> None:
    """Async helper to update TrainingDataset status."""
    from app.db.session import async_session
    async with async_session() as session:
        await session.execute(
            sa_update(TrainingDataset)
            .where(TrainingDataset.id == dataset_id)
            .values(status=status)
        )
        await session.commit()


def _update_dataset_status(dataset_id: int, status: str) -> None:
    """Sync wrapper — safe to call from Celery fork pool workers."""
    _run_async(_update_dataset_status_async(dataset_id, status))


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=300,
    acks_late=True,
)
def orchestrate_training_pipeline(
    self,
    dataset_id: int,
    scenario: str,
    model_name: str,
    source_model: str | None,
    has_annotations: bool,
    is_new_model: bool,
    train_split: float,
    test_split: float,
    val_split: float,
    epochs: int,
    image_size: int,
    frames_per_task: int,
    class_names: list[str],
    task_ids: list[int] | None,
) -> dict:
    """Маршрутизирует на соответствующий сценарий."""
    logger.info(
        "Orchestrating: dataset_id=%d, scenario=%s, model=%s",
        dataset_id, scenario, model_name,
    )

    _update_dataset_status(dataset_id, "starting")

    dispatchers = {
        "direct_train_new": _dispatch_direct_train_new,
        "fine_tune": _dispatch_fine_tune,
        "auto_annotate_then_fine_tune": _dispatch_auto_annotate_then_fine_tune,
        "manual_annotate_then_train": _dispatch_manual_annotate_then_train,
    }

    dispatcher = dispatchers.get(scenario)
    if not dispatcher:
        raise ValueError(f"Unknown scenario: {scenario}")

    dispatcher.delay(
        dataset_id=dataset_id,
        model_name=model_name,
        source_model=source_model,
        train_split=train_split,
        test_split=test_split,
        val_split=val_split,
        epochs=epochs,
        image_size=image_size,
        frames_per_task=frames_per_task,
        class_names=class_names,
        task_ids=task_ids,
    )

    return {"dataset_id": dataset_id, "scenario": scenario, "status": "orchestrated"}


def _build_dataset_and_train(
    dataset_id: int,
    model_name: str,
    source_model: str | None,
    epochs: int,
    dataset_yaml: str | None = None,
) -> dict:
    """Build YOLO dataset from annotated tasks, then trigger training."""
    _update_dataset_status(dataset_id, "building_dataset")

    effective_source = source_model if source_model else "yolo8_nano"

    # Use provided YAML path (external dataset) or generate a default one
    if not dataset_yaml:
        dataset_yaml = f"./data/datasets/{model_name}_dataset/data.yaml"

    _update_dataset_status(dataset_id, "training")

    from app.worker.tasks.trigger_training import trigger_training
    from app.api.v1.endpoints.admin import _normalize_dataset_yaml_for_inference
    trigger_training.delay(
        source_model=effective_source,
        new_model_name=model_name,
        dataset_yaml=_normalize_dataset_yaml_for_inference(dataset_yaml),
        epochs=epochs,
    )

    return {"status": "dataset_built_and_training_started", "yaml": dataset_yaml}


# ---------------------------------------------------------------------------
# Scenario dispatchers
# ---------------------------------------------------------------------------


@celery_app.task(bind=True, max_retries=3, default_retry_delay=300, acks_late=True)
def _dispatch_direct_train_new(
    self,
    dataset_id: int,
    model_name: str,
    source_model: str | None,
    train_split: float,
    test_split: float,
    val_split: float,
    epochs: int,
    image_size: int,
    frames_per_task: int,
    class_names: list[str],
    task_ids: list[int] | None,
) -> dict:
    """Scenario 1: разметка есть + новая модель → датасет → обучение с нуля."""
    logger.info("Scenario 1: direct train new model=%s", model_name)

    # Look up the dataset to get YAML path (external datasets have it set)
    ds = _run_async(_get_training_dataset(dataset_id))
    dataset_yaml = ds.yaml_path if ds else None

    return _build_dataset_and_train(dataset_id, model_name, None, epochs, dataset_yaml)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=300, acks_late=True)
def _dispatch_fine_tune(
    self,
    dataset_id: int,
    model_name: str,
    source_model: str | None,
    train_split: float,
    test_split: float,
    val_split: float,
    epochs: int,
    image_size: int,
    frames_per_task: int,
    class_names: list[str],
    task_ids: list[int] | None,
) -> dict:
    """Scenario 2: разметка есть + существующая модель → датасет → fine-tune."""
    logger.info("Scenario 2: fine-tune model=%s from %s", model_name, source_model)

    ds = _run_async(_get_training_dataset(dataset_id))
    dataset_yaml = ds.yaml_path if ds else None

    return _build_dataset_and_train(dataset_id, model_name, source_model, epochs, dataset_yaml)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=300, acks_late=True)
def _dispatch_auto_annotate_then_fine_tune(
    self,
    dataset_id: int,
    model_name: str,
    source_model: str | None,
    train_split: float,
    test_split: float,
    val_split: float,
    epochs: int,
    image_size: int,
    frames_per_task: int,
    class_names: list[str],
    task_ids: list[int] | None,
) -> dict:
    """Scenario 3: нет разметки + существующая модель → преданнотация → ручная разметка → fine-tune."""
    logger.info(
        "Scenario 3: auto-annotate tasks %s with model %s, dataset_id=%d",
        task_ids, source_model, dataset_id,
    )
    _update_dataset_status(dataset_id, "auto_annotating")

    # Dispatch auto-annotation for all photos from the specified tasks
    if task_ids and source_model:
        _run_async(_dispatch_auto_annotations(task_ids, source_model))

    # Handoff: experts correct pre-annotations in the platform
    _update_dataset_status(dataset_id, "expert_annotating")

    return {
        "status": "auto_annotation_complete",
        "next_step": "expert_annotation",
        "message": "Фото пред-аннотированы. Эксперты могут проверить и исправить разметку в платформе.",
    }


@celery_app.task(bind=True, max_retries=3, default_retry_delay=300, acks_late=True)
def _dispatch_manual_annotate_then_train(
    self,
    dataset_id: int,
    model_name: str,
    source_model: str | None,
    train_split: float,
    test_split: float,
    val_split: float,
    epochs: int,
    image_size: int,
    frames_per_task: int,
    class_names: list[str],
    task_ids: list[int] | None,
) -> dict:
    """Scenario 4: нет разметки + новая модель → ручная разметка → обучение."""
    logger.info("Scenario 4: manual annotation, dataset_id=%d", dataset_id)
    _update_dataset_status(dataset_id, "expert_annotating")

    return {
        "status": "ready_for_annotation",
        "next_step": "expert_annotation_manual",
        "message": "Задачи доступны для ручной разметки экспертами в платформе.",
    }


# ---------------------------------------------------------------------------
# Internal async helpers
# ---------------------------------------------------------------------------

async def _get_training_dataset(dataset_id: int) -> "TrainingDataset | None":
    from app.db.session import async_session
    async with async_session() as session:
        result = await session.execute(
            select(TrainingDataset).where(TrainingDataset.id == dataset_id)
        )
        return result.scalars().first()


async def _dispatch_auto_annotations(task_ids: list[int], source_model: str) -> None:
    """Dispatch auto_annotate_photo Celery task for each photo in the given tasks."""
    from app.db.models.model_version import ModelVersion
    from app.db.session import async_session
    from app.worker.tasks.auto_annotate import auto_annotate_photo

    async with async_session() as session:
        # Get photos from tasks
        result = await session.execute(
            select(TaskPhoto).where(TaskPhoto.task_id.in_(task_ids))
        )
        photos = result.scalars().all()

        # Verify source model exists
        result = await session.execute(
            select(ModelVersion).where(ModelVersion.name == source_model)
        )
        model = result.scalars().first()
        if not model:
            logger.error("Source model %s not found for auto-annotation", source_model)
            return

        for photo in photos:
            auto_annotate_photo.delay(photo.id, photo.file_path, model.name)

        await session.commit()

    logger.info("Dispatched auto-annotation for %d photos using model %s", len(photos), source_model)
