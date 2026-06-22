"""
Inference Server — HTTP-сервер для YOLO-моделей.

Эндпоинты:
  POST /predict          — запустить инференс на изображении
  POST /train/fresh      — обучить новую модель (фоновый поток, возвращает job_id)
  POST /train/fine_tune  — дообучить существующую модель (фон, job_id)
  GET  /train/{job_id}/status — статус обучения
  GET  /models           — список доступных моделей
  GET  /health           — проверка здоровья

Модели хранятся в /app/models/<model_name>/best.pt
"""
import logging
import os
import time
from pathlib import Path

import cv2
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="PetroCV Inference Server")


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------

class InferenceRequest(BaseModel):
    image_path: str
    model_name: str = "yolo8_nano"
    conf: float = 0.25


class Detection(BaseModel):
    label: str
    confidence: float
    bbox: list[float]


class InferenceResponse(BaseModel):
    detections: list[Detection]
    inference_time_sec: float
    model_name: str


class TrainRequest(BaseModel):
    model_name: str
    dataset_yaml: str
    epochs: int = 5
    batch: int = 8
    imgsz: int = 640
    device: str = "cpu"


class FineTuneRequest(BaseModel):
    source_model: str
    new_model_name: str
    dataset_yaml: str
    epochs: int = 20
    batch: int = 16
    imgsz: int = 640
    device: str = "cpu"


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.post("/predict", response_model=InferenceResponse)
async def predict(req: InferenceRequest):
    if not os.path.exists(req.image_path):
        raise HTTPException(status_code=404, detail=f"Image not found: {req.image_path}")

    image = cv2.imread(req.image_path)
    if image is None:
        raise HTTPException(status_code=400, detail="Could not read image")

    try:
        from inference.model_manager import model_manager
    except ModuleNotFoundError:
        from model_manager import model_manager

    try:
        model = model_manager.get(req.model_name)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    start = time.perf_counter()
    results = model(image, conf=req.conf, verbose=False)
    detections = []

    for r in results:
        boxes = r.boxes
        if boxes is None:
            continue
        for box in boxes:
            cls_id = int(box.cls[0])
            label = r.names.get(cls_id, str(cls_id))
            conf = float(box.conf[0])
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            detections.append(Detection(
                label=label,
                confidence=round(conf, 4),
                bbox=[round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)],
            ))

    elapsed = round(time.perf_counter() - start, 3)
    logger.info("Predict: model=%s image=%s → %d detections in %ss",
                req.model_name, req.image_path, len(detections), elapsed)

    return InferenceResponse(
        detections=detections,
        inference_time_sec=elapsed,
        model_name=req.model_name,
    )


@app.post("/train/fresh")
async def train_fresh(req: TrainRequest):
    """Start fresh training job (background thread), returns job_id immediately."""
    try:
        from inference.training import start_fresh_train_job
    except ModuleNotFoundError:
        from training import start_fresh_train_job

    try:
        result = start_fresh_train_job(
            model_name=req.model_name,
            dataset_yaml=req.dataset_yaml,
            epochs=req.epochs,
            batch=req.batch,
            imgsz=req.imgsz,
            device=req.device,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return result


@app.post("/train/fine_tune")
async def train_fine_tune(req: FineTuneRequest):
    """Start fine-tuning job (background thread), returns job_id immediately."""
    try:
        from inference.training import start_fine_tune_job
    except ModuleNotFoundError:
        from training import start_fine_tune_job

    try:
        result = start_fine_tune_job(
            source_model=req.source_model,
            new_model_name=req.new_model_name,
            dataset_yaml=req.dataset_yaml,
            epochs=req.epochs,
            batch=req.batch,
            imgsz=req.imgsz,
            device=req.device,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return result


@app.get("/train/{job_id}/status")
async def get_training_status(job_id: str):
    """Check training job progress."""
    try:
        from inference.training import get_job_status
    except ModuleNotFoundError:
        from training import get_job_status

    status = get_job_status(job_id)
    if status is None:
        raise HTTPException(status_code=404, detail=f"Training job {job_id} not found")

    return status


@app.get("/models")
async def list_models():
    try:
        from inference.model_manager import model_manager
    except ModuleNotFoundError:
        from model_manager import model_manager
    models = model_manager.list_available()
    return {"models": models}


@app.get("/health")
async def health():
    model_dir = os.getenv("MODEL_DIR", "/app/models")
    return {
        "status": "ok",
        "model_dir": model_dir,
        "model_dir_exists": os.path.exists(model_dir),
    }
