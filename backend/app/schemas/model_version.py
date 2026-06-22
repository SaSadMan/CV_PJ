from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ModelVersionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    weights_path: str
    source_model: str | None = None
    metrics: dict | None = None


class ModelVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    weights_path: str
    status: str
    is_active: bool
    source_model: str | None
    training_dataset_id: int | None
    metrics: dict | None
    created_at: datetime


class ModelVersionUpdate(BaseModel):
    status: str | None = None
    is_active: bool | None = None
    metrics: dict | None = None
