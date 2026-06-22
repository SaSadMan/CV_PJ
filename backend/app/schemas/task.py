from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TaskCreate(BaseModel):
    title: str = Field(min_length=3)
    image_path: str | None = None
    description: str | None = None
    model_version_id: int | None = None
    class_names: list[str] | None = None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    image_path: str | None
    description: str | None
    status: str
    assigned_to: int | None
    model_version_id: int | None
    task_size: int
    class_names: list[str] | None
    inference_results: list[dict] | None
    created_at: datetime


class ExpertTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    status: str
    task_size: int
    class_names: list[str] | None
    created_at: datetime


class TaskUpdate(BaseModel):
    status: str | None = None
    assigned_to: int | None = None


class AnnotationSubmit(BaseModel):
    raw_xml: str | None = None
    raw_json: dict | None = None
    comment: str | None = None

    @model_validator(mode="after")
    def _check_not_empty(self) -> "AnnotationSubmit":
        if not self.raw_xml and not self.raw_json:
            raise ValueError("Either raw_xml or raw_json must be provided")
        return self
