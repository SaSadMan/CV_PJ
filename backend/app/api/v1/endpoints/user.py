"""Эндпоинты для роли User: выбор модели, инференс."""
import logging
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.model_version import ModelVersion
from app.db.session import get_db
from app.core.security import get_current_user
from app.core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "./data/uploads"))


def _require_user(current_user: dict) -> None:
    role = current_user.get("role")
    if role not in ("user", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User or Admin access required",
        )


@router.get("/models")
async def list_active_models(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> list[dict]:
    """Список доступных моделей для инференса (все роли)."""
    _require_user(current_user)

    result = await db.execute(
        select(ModelVersion).where(
            ModelVersion.is_active == True,
            ModelVersion.status == "ready",
        ).order_by(ModelVersion.created_at.desc())
    )
    models = result.scalars().all()

    return [
        {
            "id": m.id,
            "name": m.name,
            "source_model": m.source_model,
            "metrics": m.metrics,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in models
    ]


@router.post("/predict")
async def predict(
    model_name: str = Form(...),
    file: UploadFile = File(...),
    conf: float = Form(0.25),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Загрузить фото и получить детекции на выбранной модели.

    Поток:
    1. Фото сохраняется во временную папку
    2. Отправляется запрос в inference-сервис
    3. Возвращаются детекции
    """
    _require_user(current_user)

    # Проверяем что модель существует и активна
    result = await db.execute(
        select(ModelVersion).where(
            ModelVersion.name == model_name,
            ModelVersion.is_active == True,
            ModelVersion.status == "ready",
        )
    )
    model = result.scalars().first()
    if not model:
        raise HTTPException(
            status_code=404,
            detail=f"Active model '{model_name}' not found. Use GET /models to see available models.",
        )

    # Сохраняем загруженное фото
    if not file.filename or not file.filename.lower().endswith((".jpg", ".jpeg", ".png", ".bmp", ".webp")):
        raise HTTPException(status_code=400, detail="Invalid image file type")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    ext = os.path.splitext(file.filename)[1]
    unique_name = f"predict_{uuid.uuid4().hex[:12]}{ext}"
    file_path = UPLOAD_DIR / unique_name
    content = await file.read()
    file_path.write_bytes(content)

    # Путь видимый из inference-контейнера
    inference_path = f"/app/data/uploads/{unique_name}"

    # Вызываем инференс (асинхронно, чтобы не блокировать event loop)
    import httpx
    base_url = f"http://{settings.INFERENCE_HOST}:{settings.INFERENCE_PORT}"

    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            resp = await client.post(
                f"{base_url}/predict",
                json={
                    "image_path": inference_path,
                    "model_name": model_name,
                    "conf": conf,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("Predict HTTP error: %s %s", e.response.status_code, e.response.text)
            raise HTTPException(status_code=502, detail="Inference service error")
        except httpx.RequestError as e:
            logger.error("Predict connection error: %s", e)
            raise HTTPException(status_code=502, detail="Inference service unavailable")

    # Удаляем временный файл
    try:
        file_path.unlink()
    except OSError:
        pass

    return {
        "model_name": model_name,
        "original_filename": file.filename,
        "detections": data.get("detections", []),
        "inference_time_sec": data.get("inference_time_sec"),
        "detection_count": len(data.get("detections", [])),
    }
