from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TrainingDatasetCreate(BaseModel):
    """Create dataset from expert tasks."""
    name: str = Field(min_length=2, max_length=200)
    class_names: list[str] = Field(min_length=1)
    task_ids: list[int] | None = None


class ExternalDatasetImport(BaseModel):
    """Import external dataset (Roboflow, etc.)."""
    name: str = Field(min_length=2, max_length=200)
    dataset_path: str
    yaml_path: str
    class_names: list[str] = Field(min_length=1)
    total_images: int = 0


class TrainingDatasetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    mode: str
    dataset_path: str | None
    yaml_path: str | None
    class_names: list | None
    total_images: int
    train_count: int
    val_count: int
    ready: bool
    source_task_ids: list | None
    model_name: str | None
    source_model_name: str | None
    train_split: float
    test_split: float
    val_split: float
    epochs: int
    image_size: int
    frames_per_task: int
    status: str
    created_by: int | None
    created_at: datetime


class TrainingDatasetUpdate(BaseModel):
    ready: bool | None = None
    status: str | None = None


class TrainingTriggerRequest(BaseModel):
    """Trigger training on a dataset."""
    source_model: str | None = Field(None, description="Source model for fine-tune. None = fresh training from pretrained YOLOv8n.")
    new_model_name: str = Field(min_length=2, max_length=100)
    epochs: int = Field(ge=1, le=500, default=20)


class TrainingPipelineRequest(BaseModel):
    """
    Админ запускает полный конвейер обучения.

    Сценарии:
    1. has_annotations=True, is_new_model=True  → датасет → обучение с нуля
    2. has_annotations=True, is_new_model=False → датасет → fine-tune от source_model
    3. has_annotations=False, is_new_model=False → авто-аннотация → ручная разметка → датасет → fine-tune
    4. has_annotations=False, is_new_model=True  → ручная разметка → датасет → обучение с нуля
    """
    model_name: str = Field(min_length=2, max_length=100, description="Название новой модели")
    source_model: str | None = Field(None, description="Исходная модель для fine-tune (сценарий 2/3)")
    has_annotations: bool = Field(description="Есть ли уже разметка на фото?")
    is_new_model: bool = Field(description="Новая модель или дообучение существующей?")

    train_split: float = Field(ge=0.1, le=0.95, default=0.8, description="Доля train")
    test_split: float = Field(ge=0.01, le=0.3, default=0.1, description="Доля test")
    val_split: float = Field(ge=0.01, le=0.3, default=0.1, description="Доля val")

    epochs: int = Field(ge=1, le=500, default=20)
    image_size: int = Field(ge=320, le=1280, multiple_of=32, default=640)
    frames_per_task: int = Field(ge=10, le=2000, default=200, description="Фото на задачу эксперту")

    class_names: list[str] = Field(min_length=1, description="Список классов для разметки/обучения")
    task_ids: list[int] | None = Field(None, description="ID задач с фото для обучения")

    @field_validator("val_split")
    @classmethod
    def splits_must_sum_to_one(cls, v, info: "pydantic_core.core_schema.ValidationInfo") -> float:
        values = info.data
        train = values.get("train_split", 0.8)
        test = values.get("test_split", 0.1)
        total = round(train + test + v, 2)
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"train_split + test_split + val_split must = 1.0, got {total}")
        return v


import pydantic_core
