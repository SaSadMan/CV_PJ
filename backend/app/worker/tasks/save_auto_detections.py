"""Celery-задача: сохранение автоматических детекций в БД."""
import logging
import threading

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.core.config import settings
from app.db.models.task import Task
from app.db.models.task_photo import TaskPhoto
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


def _run_async(coro):
    """Run an async coroutine in a new thread with its own event loop."""
    result = []
    exc = []

    def _thread_target():
        try:
            result.append(__import__("asyncio").run(coro))
        except Exception as e:
            exc.append(e)

    t = threading.Thread(target=_thread_target, daemon=True)
    t.start()
    t.join(timeout=30)
    if exc:
        raise exc[0]
    return result[0]


@celery_app.task(bind=True, max_retries=2, default_retry_delay=10)
def save_auto_detections(
    self,
    task_photo_id: int,
    detections: list[dict],
    inference_time_sec: float,
) -> dict:
    """Сохранить результаты авто-разметки одного изображения."""

    async def _save():
        engine = create_async_engine(settings.DATABASE_URL, pool_size=1, max_overflow=0)
        Session = async_sessionmaker(engine, expire_on_commit=False)
        async with Session() as db:
            result = await db.execute(
                select(TaskPhoto).where(TaskPhoto.id == task_photo_id)
            )
            photo = result.scalars().first()

            if photo is None:
                logger.error("TaskPhoto %d not found", task_photo_id)
                await engine.dispose()
                return

            photo.auto_detections = detections
            photo.inference_time_sec = inference_time_sec
            task_id = photo.task_id
            await db.commit()

            logger.info("Saved %d detections for TaskPhoto %d", len(detections), task_photo_id)

            annotated_count = (await db.execute(
                select(func.count(TaskPhoto.id)).where(
                    TaskPhoto.task_id == task_id,
                    TaskPhoto.auto_detections.isnot(None),
                )
            )).scalar()

            total_count = (await db.execute(
                select(func.count(TaskPhoto.id)).where(TaskPhoto.task_id == task_id)
            )).scalar()

            if annotated_count == total_count and total_count > 0:
                result = await db.execute(
                    select(Task).where(Task.id == task_id)
                )
                task = result.scalars().first()
                if task and task.status == "auto_annotating":
                    task.status = "available"
                    await db.commit()
                    logger.info(
                        "Task %d auto-annotation complete (%d/%d photos), status -> available",
                        task_id, annotated_count, total_count,
                    )

        await engine.dispose()

    _run_async(_save())

    return {"task_photo_id": task_photo_id, "detections_count": len(detections)}
