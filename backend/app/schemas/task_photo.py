from pydantic import BaseModel, ConfigDict, Field


class TaskPhotoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    file_path: str
    original_name: str
    auto_detections: list[dict] | None
    expert_detections: list[dict] | None
    inference_time_sec: float | None


class PhotoAnnotationSubmit(BaseModel):
    """Expert-corrected detections for a single photo."""
    detections: list[dict] = Field(..., description="Corrected YOLO-format detections: [{class_id, conf, bbox: [x, y, w, h]}]")
    comment: str | None = None


class PhotoUpload(BaseModel):
    """Schema for batch photo upload request."""
    task_title: str = Field(min_length=3, max_length=255)
    model_name: str | None = None
    task_size: int = Field(ge=1, default=200)
    description: str | None = None
