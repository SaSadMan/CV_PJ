"""Celery-задача: запуск асинхронного обучения через inference-сервис.

Поток работы:
  1. POST /train/fresh или POST /train/fine_tune -> получает job_id (возвращается мгновенно)
  2. Сохраняет job_id в ModelVersion.note (или через active_jobs в БД)
  3. Периодически опрашивает GET /train/{job_id}/status
  4. Когда статус = "completed" или "failed" -> вызывает complete_training.delay()

Важно: задача НЕ блокируется на весь период обучения.
Она запускает опрос и возвращается, чтобы Celery-воркер мог брать другие задачи.
"""
import logging
import time

import httpx

from app.core.config import settings
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)

# Интервал между проверками статуса обучения (секунды)
POLL_INTERVAL = 10
# Максимальное время ожидания перед повторной попыткой (секунды)
MAX_POLL_DURATION = 24 * 3600  # 24 часа


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=120,
    acks_late=True,
)
def trigger_training(
    self,
    source_model: str | None,
    new_model_name: str,
    dataset_yaml: str,
    epochs: int = 20,
) -> dict:
    """
    Запустить обучение модели и начать опрос статуса.

    Аргументы:
      source_model — имя исходной модели для fine-tune. None = обучение с нуля (fresh)
      new_model_name — имя новой версии модели
      dataset_yaml — путь к YAML-конфигу датасета (видимый из inference-контейнера)
      epochs — количество эпох обучения

    Возвращает:
      {"job_id": "...", "model_name": "...", "status": "started"}
    """
    base_url = f"http://{settings.INFERENCE_HOST}:{settings.INFERENCE_PORT}"

    # Choose endpoint: fresh train (no source) vs fine-tune (has source)
    if source_model:
        url = f"{base_url}/train/fine_tune"
        payload = {
            "source_model": source_model,
            "new_model_name": new_model_name,
            "dataset_yaml": dataset_yaml,
            "epochs": epochs,
            "batch": 8,
            "imgsz": 640,
            "device": "cpu",
        }
        logger.info(
            "Training trigger (fine-tune): %s -> %s, yaml=%s, epochs=%d, imgsz=640",
            source_model, new_model_name, dataset_yaml, epochs,
        )
    else:
        url = f"{base_url}/train/fresh"
        payload = {
            "model_name": new_model_name,
            "dataset_yaml": dataset_yaml,
            "epochs": epochs,
            "batch": 8,
            "imgsz": 640,
            "device": "cpu",
        }
        logger.info(
            "Training trigger (fresh): %s, yaml=%s, epochs=%d, imgsz=640",
            new_model_name, dataset_yaml, epochs,
        )

    try:
        resp = httpx.post(
            url,
            json=payload,
            timeout=30.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPStatusError as e:
        logger.error("Training HTTP error: %s %s", e.response.status_code, e.response.text)
        # 4xx = client error (missing source model, bad payload) — don't retry
        if e.response.status_code >= 400 and e.response.status_code < 500:
            raise
        raise self.retry(exc=e, countdown=60 * (2 ** self.request.retries))
    except httpx.RequestError as e:
        logger.error("Training connection error: %s", e)
        raise self.retry(exc=e, countdown=60 * (2 ** self.request.retries))

    job_id = data.get("job_id")
    if not job_id:
        raise ValueError(f"Inference server returned no job_id: {data}")

    logger.info("Training job %s started for model %s", job_id, new_model_name)

    # Start background polling
    poll_training_status.delay(job_id, new_model_name, base_url)

    return {
        "job_id": job_id,
        "model_name": new_model_name,
        "status": "started",
    }


@celery_app.task(
    bind=True,
    max_retries=8640,  # 8640 × 10s = 24h max polling
    default_retry_delay=30,
    acks_late=True,
)
def poll_training_status(
    self,
    job_id: str,
    new_model_name: str,
    base_url: str,
) -> dict:
    """
    Опрашивать статус обучения с интервалом POLL_INTERVAL.

    Когда обучение завершится (статус "completed" или "failed"),
    вызовет complete_training.delay() для обновления БД.
    """
    url = f"{base_url}/train/{job_id}/status"

    try:
        resp = httpx.get(url, timeout=60.0)
        resp.raise_for_status()
        status_data = resp.json()
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            logger.error("Training job %s not found on inference server", job_id)
            return {"error": "Job not found", "job_id": job_id}
        logger.error("Poll HTTP error: %s %s", e.response.status_code, e.response.text)
        raise self.retry(exc=e, countdown=30 * (2 ** self.request.retries))
    except httpx.RequestError as e:
        logger.error("Poll connection error: %s", e)
        raise self.retry(exc=e, countdown=30 * (2 ** self.request.retries))

    current_status = status_data.get("status", "unknown")
    logger.info("Training job %s status: %s", job_id, current_status)

    if current_status in ("completed", "failed"):
        from app.worker.tasks.complete_training import complete_training
        complete_training.delay(new_model_name, job_id, base_url, status_data)
        return {"job_id": job_id, "status": current_status, "action": "complete_training_triggered"}

    logger.info("Training job %s still %s, retrying in %ds", job_id, current_status, POLL_INTERVAL)
    raise self.retry(countdown=POLL_INTERVAL)
