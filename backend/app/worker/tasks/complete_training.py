"""Celery-задача: обновление статуса модели в БД после завершения обучения.

Эта задача вызывается из poll_training_status, когда inference-сервис
сообщает статус "completed" или "failed".

Что делает:
  1. Находит запись ModelVersion по name
  2. Обновляет status: "ready" при успехе, "failed" при ошибке
  3. Сохраняет weights_path, metrics из ответа inference-сервиса
  4. Логгирует результат
"""
import logging
import threading

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.model_version import ModelVersion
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
    t.join(timeout=30)
    if exc:
        raise exc[0]
    return result[0]


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    acks_late=True,
)
def complete_training(
    self,
    new_model_name: str,
    job_id: str,
    base_url: str,
    status_data: dict | None = None,
) -> dict:
    """
    Обновить запись ModelVersion в БД после завершения обучения.

    Аргументы:
      new_model_name — имя модели в БД (соответствует ModelVersion.name)
      job_id — идентификатор задачи обучения (для логирования / повторного опроса)
      base_url — URL inference-сервиса (для получения финального статуса, если status_data пустой)
      status_data — данные статуса из inference-сервиса (если уже получены)
    """
    # Если status_data не передан (например при повторной попытке), запрашиваем заново
    if status_data is None:
        try:
            resp = httpx.get(f"{base_url}/train/{job_id}/status", timeout=10.0)
            resp.raise_for_status()
            status_data = resp.json()
        except httpx.RequestError as e:
            logger.error("Failed to fetch final status for job %s: %s", job_id, e)
            raise self.retry(exc=e)

    job_status = status_data.get("status", "unknown")

    # Асинхронное обновление БД через thread-safe обёртку
    result = _run_async(_update_model_version_async(new_model_name, job_id, status_data))

    logger.info(
        "Training complete: model=%s, job=%s, status=%s, db_result=%s",
        new_model_name, job_id, job_status, result,
    )

    return {
        "model_name": new_model_name,
        "job_id": job_id,
        "training_status": job_status,
        "db_updated": result,
    }


async def _update_model_version_async(model_name: str, job_id: str, status_data: dict) -> str:
    """
    Async core logic for updating ModelVersion in DB.

    Called via _run_async() to avoid event loop conflicts in Celery fork pool workers.

    Returns:
      "updated" — if record found and updated
      "not_found" — if no model with this name exists in DB
    """
    # Create engine/session inside the thread's event loop to avoid
    # "Future attached to a different loop" errors with Celery fork pool.
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from app.core.config import settings

    engine = create_async_engine(settings.DATABASE_URL, pool_size=1, max_overflow=0)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with Session() as db:
            result = await db.execute(
                select(ModelVersion).where(ModelVersion.name == model_name)
            )
            model_version = result.scalars().first()

            if model_version is None:
                logger.warning(
                    "ModelVersion '%s' not found in DB — training job %s completed "
                    "but no record to update. Create the record before triggering training.",
                    model_name, job_id,
                )
                return "not_found"

            job_status = status_data.get("status", "unknown")

            if job_status == "completed":
                model_version.status = "ready"
                weights_path = status_data.get("weights_path")
                if weights_path:
                    model_version.weights_path = weights_path
                metrics = status_data.get("metrics")
                if metrics:
                    model_version.metrics = metrics
            elif job_status == "failed":
                model_version.status = "failed"
                error = status_data.get("error")
                if error:
                    model_version.metrics = {"error": error}
            else:
                logger.warning(
                    "Unexpected training status '%s' for job %s, model %s",
                    job_status, job_id, model_name,
                )
                return "unchanged"

            await db.commit()

            # Also update associated TrainingDataset status
            if model_version.training_dataset_id:
                from app.db.models.training_dataset import TrainingDataset
                from sqlalchemy import update as sa_update

                dataset_status = "completed" if job_status == "completed" else "failed"
                await db.execute(
                    sa_update(TrainingDataset)
                    .where(TrainingDataset.id == model_version.training_dataset_id)
                    .values(status=dataset_status)
                )
                await db.commit()

            return "updated"
    finally:
        await engine.dispose()
