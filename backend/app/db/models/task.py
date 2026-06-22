from datetime import datetime

from sqlalchemy import func, Integer, String, Text, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255))
    image_path: Mapped[str | None] = mapped_column(String(1024), default=None)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    status: Mapped[str] = mapped_column(String(50), default="pending")
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id"), default=None)
    task_size: Mapped[int] = mapped_column(Integer, default=0)
    class_names: Mapped[list[str] | None] = mapped_column(JSONB, default=None)
    inference_results: Mapped[list | None] = mapped_column(JSONB, default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    annotations: Mapped[list["Annotation"]] = relationship("Annotation", back_populates="task")
    photos: Mapped[list["TaskPhoto"]] = relationship("TaskPhoto", back_populates="task", cascade="all, delete-orphan")
    model_version: Mapped["ModelVersion | None"] = relationship("ModelVersion")

    def is_assigned_to(self, user_id: int) -> bool:
        return self.assigned_to == user_id


from app.db.models.annotation import Annotation
from app.db.models.model_version import ModelVersion
from app.db.models.task_photo import TaskPhoto
