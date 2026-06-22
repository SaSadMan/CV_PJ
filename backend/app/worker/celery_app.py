from celery import Celery
from app.core.config import settings

celery_app = Celery(
    settings.APP_NAME,
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.worker.tasks.remote_inference",
        "app.worker.tasks.local_inference",
        "app.worker.tasks.save_inference",
        "app.worker.tasks.auto_annotate",
        "app.worker.tasks.save_auto_detections",
        "app.worker.tasks.trigger_training",
        "app.worker.tasks.orchestrate_training",
        "app.worker.tasks.complete_training",
    ]
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)