from sqlalchemy import Integer, String, Float, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class TaskPhoto(Base):
    __tablename__ = "task_photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))
    file_path: Mapped[str] = mapped_column(String(1024))
    original_name: Mapped[str] = mapped_column(String(255))
    auto_detections: Mapped[list | None] = mapped_column(JSONB, default=None)
    expert_detections: Mapped[list | None] = mapped_column(JSONB, default=None)
    inference_time_sec: Mapped[float | None] = mapped_column(Float, default=None)

    task: Mapped["Task"] = relationship("Task", back_populates="photos")
