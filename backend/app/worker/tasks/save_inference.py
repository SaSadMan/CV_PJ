"""Celery callback that saves inference results from the remote server to the database."""
import logging
import threading

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.task import Task
from app.db.session import async_session as session_factory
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
def save_inference_results(
    self,
    task_id: int,
    detections: list[dict],
    inference_time_sec: float,
) -> dict:
    """Persist remote inference results into PostgreSQL."""
    logger.info("Saving inference results for task %d (%d detections)", task_id, len(detections))

    async def _save():
        async with session_factory() as db:
            result = await db.execute(select(Task).where(Task.id == task_id))
            task = result.scalars().first()

            if task is None:
                logger.error("Task %d not found for saving inference results", task_id)
                return

            task.inference_results = detections
            task.status = "processed"
            await db.commit()

            logger.info(
                "Task %d marked as processed. %d detections saved.",
                task_id, len(detections),
            )

    _run_async(_save())

    return {"task_id": task_id, "status": "processed", "detections_count": len(detections)}
