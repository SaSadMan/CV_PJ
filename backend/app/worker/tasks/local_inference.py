"""
Celery-задача: вызывает локальный inference-сервис (контейнер в Docker Compose).

Отличается от remote_inference тем, что:
  - Обращается к сервису "inference" по внутренней сети Docker (не через SSH-туннель)
  - Поддерживает выбор модели через параметр model_name
  - Использует INFERENCE_HOST/INFERENCE_PORT из конфига (по умолчанию "inference:8905")
"""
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
def run_local_inference(
    self,
    task_id: int,
    image_path: str,
    model_name: str = "yolo8_nano",
) -> dict:
    """
    Вызвать inference-сервис (локальный контейнер) для детекции на изображении.

    Аргументы:
      task_id    — ID задачи из БД
      image_path — путь к изображению (должен быть виден из inference-контейнера)
      model_name — имя модели из /app/models/<model_name>/best.pt
    """
    base_url = f"http://{settings.INFERENCE_HOST}:{settings.INFERENCE_PORT}"
    url = f"{base_url}/predict"

    logger.info(
        "Local inference: task_id=%d model=%s image=%s url=%s",
        task_id, model_name, image_path, url,
    )

    start = time.perf_counter()

    try:
        resp = httpx.post(
            url,
            json={
                "image_path": image_path,
                "model_name": model_name,
                "conf": 0.25,
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPStatusError as e:
        logger.error(
            "Local inference HTTP error: %s %s",
            e.response.status_code, e.response.text,
        )
        raise self.retry(exc=e, countdown=30 * (2 ** self.request.retries))
    except httpx.RequestError as e:
        logger.error("Local inference connection error: %s", e)
        raise self.retry(exc=e, countdown=30 * (2 ** self.request.retries))

    elapsed = round(time.perf_counter() - start, 3)
    detections = data["detections"]

    logger.info(
        "Local inference done: task_id=%d model=%s detections=%d time=%ss",
        task_id, model_name, len(detections), elapsed,
    )

    # Chain: сохранить результаты в БД
    from app.worker.tasks.save_inference import save_inference_results
    save_inference_results.delay(task_id, detections, elapsed)

    return {
        "task_id": task_id,
        "model_name": model_name,
        "detections": detections,
        "inference_time_sec": elapsed,
    }
