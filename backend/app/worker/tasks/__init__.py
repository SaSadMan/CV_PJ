"""Celery task module — entry point for task discovery."""
from app.worker.tasks.remote_inference import run_remote_inference  # noqa: F401
from app.worker.tasks.local_inference import run_local_inference  # noqa: F401
from app.worker.tasks.save_inference import save_inference_results  # noqa: F401
from app.worker.tasks.auto_annotate import auto_annotate_photo  # noqa: F401
from app.worker.tasks.save_auto_detections import save_auto_detections  # noqa: F401
from app.worker.tasks.trigger_training import trigger_training, poll_training_status  # noqa: F401
from app.worker.tasks.complete_training import complete_training  # noqa: F401
from app.worker.tasks.orchestrate_training import orchestrate_training_pipeline  # noqa: F401
