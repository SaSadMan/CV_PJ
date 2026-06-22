import json
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.task import ExpertTaskResponse, AnnotationSubmit
from app.schemas.task_photo import TaskPhotoResponse, PhotoAnnotationSubmit
from app.db.models.task import Task
from app.db.models.task_photo import TaskPhoto
from app.db.models.annotation import Annotation
from app.db.models.model_version import ModelVersion
from app.db.models.user import User
from app.db.session import get_db
from app.core.security import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


def _require_expert(current_user: dict) -> None:
    role = current_user.get("role")
    if role not in ("expert", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Expert or Admin access required",
        )


@router.get("/available", response_model=list[ExpertTaskResponse])
async def get_available_tasks(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> list[ExpertTaskResponse]:
    """Список доступных для взятия задач (статус available)."""
    _require_expert(current_user)

    result = await db.execute(
        select(Task).where(
            Task.status.in_(["available", "auto_annotating"]),
        ).order_by(Task.created_at.asc())
    )
    tasks = result.scalars().all()
    return [ExpertTaskResponse.model_validate(t) for t in tasks]


@router.get("/my", response_model=list[ExpertTaskResponse])
async def get_my_tasks(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> list[ExpertTaskResponse]:
    """Задачи, назначенные текущему эксперту (в работе)."""
    _require_expert(current_user)
    user_id = current_user.get("user_id")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User ID missing from token. Re-login to get a valid token.",
        )

    result = await db.execute(
        select(Task).where(
            Task.assigned_to == user_id,
            Task.status == "in_progress",
        )
    )
    tasks = result.scalars().all()
    return [ExpertTaskResponse.model_validate(t) for t in tasks]


@router.post("/tasks/{task_id}/take", response_model=ExpertTaskResponse)
async def take_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> ExpertTaskResponse:
    """Эксперт берёт задачу в работу. Статус → in_progress."""
    _require_expert(current_user)
    user_id = current_user.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=400, detail="User ID missing from token")

    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalars().first()

    if task is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    if task.status not in ("available", "auto_annotating"):
        raise HTTPException(
            status_code=409,
            detail=f"Task is not available (current status: '{task.status}')",
        )

    task.status = "in_progress"
    task.assigned_to = user_id
    await db.commit()
    await db.refresh(task)

    logger.info("Expert %s took task %s", user_id, task_id)
    return ExpertTaskResponse.model_validate(task)


@router.post("/tasks/{task_id}/complete", response_model=dict)
async def complete_task(
    task_id: int,
    payload: AnnotationSubmit | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Эксперт завершает задачу. Статус → completed."""
    _require_expert(current_user)
    user_id = current_user.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=400, detail="User ID missing from token")

    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalars().first()

    if task is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    if task.status != "in_progress":
        raise HTTPException(
            status_code=409,
            detail=f"Task must be 'in_progress' (current: '{task.status}')",
        )

    if not task.is_assigned_to(user_id):
        raise HTTPException(status_code=403, detail="This task is not assigned to you")

    # Сохраняем аннотацию если предоставлена
    if payload:
        annotation = Annotation(
            task_id=task.id,
            expert_id=user_id,
            raw_xml=payload.raw_xml,
            raw_json=json.dumps(payload.raw_json) if payload.raw_json else None,
            comment=payload.comment,
        )
        db.add(annotation)

    task.status = "completed"
    await db.commit()

    logger.info("Expert %s completed task %s", user_id, task_id)

    return {
        "task_id": task_id,
        "status": "completed",
        "message": "Task completed. Admin can now trigger retraining.",
    }


@router.put("/tasks/{task_id}/submit", response_model=dict)
async def submit_annotation(
    payload: AnnotationSubmit,
    task_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Submit annotation for an assigned task (legacy endpoint, kept for compatibility)."""
    user_id = current_user.get("user_id")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User ID missing from token. Re-login to get a valid token.",
        )

    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalars().first()

    if task is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    if not task.is_assigned_to(user_id):
        raise HTTPException(status_code=403, detail="This task is not assigned to you")

    annotation = Annotation(
        task_id=task.id,
        expert_id=user_id,
        raw_xml=payload.raw_xml,
        raw_json=json.dumps(payload.raw_json) if payload.raw_json else None,
        comment=payload.comment,
    )
    task.status = "annotated"
    db.add(annotation)

    try:
        await db.commit()
        await db.refresh(annotation)
        logger.info("Expert %s submitted annotation %s for task %s", user_id, annotation.id, task_id)
    except Exception:
        await db.rollback()
        logger.exception("Failed to submit annotation for task %s", task_id)
        raise HTTPException(status_code=500, detail="Failed to save annotation")

    return {"annotation_id": annotation.id, "task_status": task.status}


# ---------------------------------------------------------------------------
# Task photo endpoints (expert views/corrects auto-detections per photo)
# ---------------------------------------------------------------------------

@router.get("/tasks/{task_id}/photos", response_model=dict)
async def get_task_photos(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Вернуть все фото задачи с авто-детекциями для просмотра экспертом."""
    _require_expert(current_user)

    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalars().first()
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    photos_result = await db.execute(
        select(TaskPhoto).where(TaskPhoto.task_id == task_id).order_by(TaskPhoto.id)
    )
    photos = photos_result.scalars().all()

    annotated_count = sum(1 for p in photos if p.expert_detections is not None)

    return {
        "task_id": task.id,
        "task_title": task.title,
        "status": task.status,
        "class_names": task.class_names or [],
        "total_photos": len(photos),
        "annotated_photos": annotated_count,
        "photos": [TaskPhotoResponse.model_validate(p).model_dump() for p in photos],
    }


@router.post("/tasks/{task_id}/photos/{photo_id}/annotate", response_model=TaskPhotoResponse)
async def annotate_photo(
    task_id: int,
    photo_id: int,
    payload: PhotoAnnotationSubmit,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> TaskPhotoResponse:
    """Эксперт сохраняет исправленные детекции для одного фото."""
    _require_expert(current_user)

    # Проверяем что фото принадлежит задаче
    photo_result = await db.execute(
        select(TaskPhoto).where(TaskPhoto.id == photo_id, TaskPhoto.task_id == task_id)
    )
    photo = photo_result.scalars().first()
    if photo is None:
        raise HTTPException(status_code=404, detail=f"TaskPhoto {photo_id} not found in task {task_id}")

    # Сохраняем исправленные детекции поверх авто-детекций
    photo.expert_detections = payload.detections
    if payload.comment:
        # Прикрепляем комментарий к существующей аннотации или создаём новую
        ann_result = await db.execute(
            select(Annotation).where(Annotation.task_id == task_id)
        )
        ann = ann_result.scalars().first()
        if ann:
            ann.comment = payload.comment
        else:
            ann = Annotation(
                task_id=task_id,
                expert_id=current_user.get("user_id"),
                comment=payload.comment,
            )
            db.add(ann)

    await db.commit()
    await db.refresh(photo)

    logger.info("Expert %s annotated photo %d in task %d", current_user.get("user_id"), photo_id, task_id)
    return TaskPhotoResponse.model_validate(photo)


@router.get("/tasks/{task_id}/photos/{photo_id}/download")
async def download_photo(
    task_id: int,
    photo_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Скачать изображение задачи для просмотра экспертом."""
    _require_expert(current_user)

    photo_result = await db.execute(
        select(TaskPhoto).where(TaskPhoto.id == photo_id, TaskPhoto.task_id == task_id)
    )
    photo = photo_result.scalars().first()
    if photo is None:
        raise HTTPException(status_code=404, detail=f"TaskPhoto {photo_id} not found")

    file_path = Path(photo.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {photo.file_path}")

    return FileResponse(
        str(file_path),
        media_type="image/jpeg",
        filename=photo.original_name,
    )