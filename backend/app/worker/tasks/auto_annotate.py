"""Celery-задача: автоматическая разметка батча фотографий через inference-сервис."""
import logging
import time

import httpx

from app.core.config import settings
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    acks_late=True,
)
def auto_annotate_photo(
    self,
    task_photo_id: int,
    file_path: str,
    model_name: str,
) -> dict:
    """
    Запустить инференс на одном изображении и вернуть детекции.

    Результат сохраняется в БД отдельной задачей save_auto_detections.
    """
    base_url = f"http://{settings.INFERENCE_HOST}:{settings.INFERENCE_PORT}"
    url = f"{base_url}/predict"

    logger.info("Auto-annotate: task_photo_id=%d model=%s path=%s", task_photo_id, model_name, file_path)

    start = time.perf_counter()

    try:
        resp = httpx.post(
            url,
            json={
                "image_path": file_path,
                "model_name": model_name,
                "conf": 0.25,
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPStatusError as e:
        logger.error("Auto-annotate HTTP error: %s %s", e.response.status_code, e.response.text)
        raise self.retry(exc=e, countdown=30 * (2 ** self.request.retries))
    except httpx.RequestError as e:
        logger.error("Auto-annotate connection error: %s", e)
        raise self.retry(exc=e, countdown=30 * (2 ** self.request.retries))

    elapsed = round(time.perf_counter() - start, 3)
    detections = data.get("detections", [])

    logger.info("Auto-annotate done: task_photo_id=%d detections=%d time=%ss", task_photo_id, len(detections), elapsed)

    # Сохраняем результат в БД
    from app.worker.tasks.save_auto_detections import save_auto_detections
    save_auto_detections.delay(task_photo_id, detections, elapsed)

    return {
        "task_photo_id": task_photo_id,
        "detections_count": len(detections),
        "inference_time_sec": elapsed,
    }
