"""Celery task that calls the remote inference server on the GPU node."""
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
def run_remote_inference(self, task_id: int, image_path: str) -> dict:
    """Call the remote inference server and return detections.

    Raises MaxRetriesExceeded if the server is unreachable after 3 attempts.
    """
    base_url = f"http://{settings.REMOTE_INFERENCE_HOST}:{settings.REMOTE_INFERENCE_PORT}"
    url = f"{base_url}/predict"

    logger.info(
        "Remote inference: task_id=%d image=%s url=%s",
        task_id, image_path, url,
    )

    start = time.perf_counter()

    try:
        resp = httpx.post(
            url,
            json={"image_path": image_path, "conf": 0.25},
            timeout=120.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPStatusError as e:
        logger.error("Remote inference HTTP error: %s %s", e.response.status_code, e.response.text)
        raise self.retry(exc=e, countdown=30 * (2 ** self.request.retries))
    except httpx.RequestError as e:
        logger.error("Remote inference connection error: %s", e)
        raise self.retry(exc=e, countdown=30 * (2 ** self.request.retries))

    elapsed = round(time.perf_counter() - start, 3)
    detections = data["detections"]

    logger.info(
        "Remote inference done: task_id=%d detections=%d time=%ss",
        task_id, len(detections), elapsed,
    )

    # Chain: save results to database
    from app.worker.tasks.save_inference import save_inference_results
    save_inference_results.delay(task_id, detections, elapsed)

    return {
        "task_id": task_id,
        "detections": detections,
        "inference_time_sec": elapsed,
    }
