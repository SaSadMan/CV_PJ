"""
Модуль обучения/дообучения YOLO-моделей.

Поддерживает два режима:
  1. **Fresh training** — обучение "пустой" модели (yolov8n.pt) на новом датасете
  2. **Fine-tuning** — дообучение существующих весов на новых данных

Обучение запускается в фоновом потоке, чтобы HTTP-эндпоинты не блокировались.
Статус отслеживается через глобальный словарь active_jobs.
"""
import logging
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_HERE = Path(__file__).resolve().parent
_MODEL_DIR_DEFAULT = _HERE / "models"
_RUNS_DIR_DEFAULT = _HERE.parent / "runs"

MODEL_DIR = os.getenv("MODEL_DIR", str(_MODEL_DIR_DEFAULT))
RUNS_DIR = os.getenv("RUNS_DIR", str(_RUNS_DIR_DEFAULT))

# Registry of running training jobs: job_id -> {"status", "result", "error", ...}
active_jobs: dict[str, dict[str, Any]] = {}


def _run_training_in_thread(
    job_id: str,
    source_weights: str | None,
    new_model_name: str,
    dataset_yaml: str,
    epochs: int,
    batch: int,
    imgsz: int,
    device: str,
) -> None:
    """Execute training in a background thread and update active_jobs when done."""
    active_jobs[job_id]["status"] = "running"
    active_jobs[job_id]["started_at"] = time.time()

    try:
        from ultralytics import YOLO

        # Load model: pretrained YOLOv8n if no source, otherwise fine-tune from existing weights
        if source_weights:
            model = YOLO(source_weights)
        else:
            model = YOLO("yolov8n.pt")

        project_dir = Path(RUNS_DIR) / "train"
        project_dir.mkdir(parents=True, exist_ok=True)

        start = time.perf_counter()

        results = model.train(
            data=dataset_yaml,
            epochs=epochs,
            batch=batch,
            imgsz=imgsz,
            device=device,
            name=new_model_name,
            project=str(project_dir),
            exist_ok=True,
            verbose=True,
        )

        elapsed = round(time.perf_counter() - start, 1)

        # Copy best weights to models/<model_name>/best.pt
        runs = sorted(
            [d for d in project_dir.iterdir() if d.is_dir() and d.name.startswith(new_model_name)],
            key=lambda d: d.name,
            reverse=True,
        )
        results_dir = str(runs[0]) if runs else None
        weights_path = str(Path(MODEL_DIR) / new_model_name / "best.pt")

        if runs:
            best_weights = runs[0] / "weights" / "best.pt"
            if best_weights.exists():
                dest_dir = Path(MODEL_DIR) / new_model_name
                dest_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(best_weights), str(weights_path))
                logger.info("Copied best weights to %s", weights_path)

        metrics = {}
        if hasattr(results, "box_map50"):
            metrics["box_map"] = float(results.box_map50)

        active_jobs[job_id].update(
            status="completed",
            completed_at=time.time(),
            model_name=new_model_name,
            weights_path=weights_path,
            results_dir=results_dir,
            training_time_sec=elapsed,
            metrics=metrics,
        )
        logger.info("Training job %s completed: %s in %ss", job_id, new_model_name, elapsed)

    except Exception as e:
        logger.exception("Training job %s failed: %s", job_id, e)
        active_jobs[job_id].update(
            status="failed",
            error=str(e),
            completed_at=time.time(),
        )


def start_fine_tune_job(
    source_model: str,
    new_model_name: str,
    dataset_yaml: str,
    epochs: int = 5,
    batch: int = 8,
    imgsz: int = 640,
    device: str = "cpu",
) -> dict:
    """
    Queue a fine-tuning job and return immediately with a job_id.

    Caller can poll GET /train/{job_id}/status to check progress.
    """
    source_weights = Path(MODEL_DIR) / source_model / "best.pt"
    if not source_weights.exists():
        available = _list_available_models()
        raise FileNotFoundError(
            f"Source model weights not found: {source_weights}. "
            f"Available models: {available}"
        )

    job_id = uuid.uuid4().hex[:12]
    active_jobs[job_id] = {
        "status": "queued",
        "model_name": new_model_name,
        "source_model": source_model,
        "created_at": time.time(),
    }

    thread = threading.Thread(
        target=_run_training_in_thread,
        args=(job_id, str(source_weights), new_model_name, dataset_yaml, epochs, batch, imgsz, device),
        daemon=True,
    )
    thread.start()
    active_jobs[job_id]["thread"] = thread

    logger.info("Started fine-tune job %s: %s -> %s", job_id, source_model, new_model_name)
    return {"job_id": job_id, "status": "queued", "model_name": new_model_name}


def start_fresh_train_job(
    model_name: str,
    dataset_yaml: str,
    epochs: int = 100,
    batch: int = 8,
    imgsz: int = 640,
    device: str = "cpu",
) -> dict:
    """Queue a fresh training job (from pretrained YOLOv8n) and return immediately."""
    job_id = uuid.uuid4().hex[:12]
    active_jobs[job_id] = {
        "status": "queued",
        "model_name": model_name,
        "created_at": time.time(),
    }

    thread = threading.Thread(
        target=_run_training_in_thread,
        args=(job_id, None, model_name, dataset_yaml, epochs, batch, imgsz, device),
        daemon=True,
    )
    thread.start()
    active_jobs[job_id]["thread"] = thread

    logger.info("Started fresh train job %s: %s", job_id, model_name)
    return {"job_id": job_id, "status": "queued", "model_name": model_name}


def get_job_status(job_id: str) -> dict | None:
    """Return job status without internal thread reference."""
    job = active_jobs.get(job_id)
    if job is None:
        return None
    result = {k: v for k, v in job.items() if k != "thread"}
    return result


def _list_available_models() -> list[str]:
    """Return names of all available models in MODEL_DIR."""
    models = []
    model_dir_path = Path(MODEL_DIR)
    if model_dir_path.exists():
        for name_dir in model_dir_path.iterdir():
            if name_dir.is_dir() and (name_dir / "best.pt").exists():
                models.append(name_dir.name)
    return models
