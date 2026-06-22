from datetime import datetime

from sqlalchemy import func, Integer, String, Boolean, Float, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class TrainingDataset(Base):
    __tablename__ = "training_datasets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200))
    # "external" — imported from Roboflow or similar
    # "expert" — built from expert-annotated task photos
    mode: Mapped[str] = mapped_column(String(20))
    dataset_path: Mapped[str | None] = mapped_column(String(1024), default=None)
    yaml_path: Mapped[str | None] = mapped_column(String(1024), default=None)
    class_names: Mapped[list | None] = mapped_column(JSONB, default=None)
    total_images: Mapped[int] = mapped_column(Integer, default=0)
    train_count: Mapped[int] = mapped_column(Integer, default=0)
    val_count: Mapped[int] = mapped_column(Integer, default=0)
    ready: Mapped[bool] = mapped_column(Boolean, default=False)
    # Task IDs that contributed to this dataset (expert mode)
    source_task_ids: Mapped[list | None] = mapped_column(JSONB, default=None)

    # Training configuration
    model_name: Mapped[str | None] = mapped_column(String(100), default=None)
    source_model_name: Mapped[str | None] = mapped_column(String(100), default=None)
    train_split: Mapped[float] = mapped_column(Float, default=0.8)
    test_split: Mapped[float] = mapped_column(Float, default=0.1)
    val_split: Mapped[float] = mapped_column(Float, default=0.1)
    epochs: Mapped[int] = mapped_column(Integer, default=20)
    image_size: Mapped[int] = mapped_column(Integer, default=640)
    frames_per_task: Mapped[int] = mapped_column(Integer, default=200)
    # Pipeline status: pending, auto_annotating, expert_annotating, building_dataset, training, completed, failed
    status: Mapped[str] = mapped_column(String(30), default="pending")

    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    models: Mapped[list["ModelVersion"]] = relationship(
        "ModelVersion", back_populates="training_dataset"
    )
    created_by_user: Mapped["User | None"] = relationship("User")

    def __repr__(self) -> str:
        return f"<TrainingDataset(id={self.id}, name={self.name!r}, status={self.status!r})>"


from app.db.models.model_version import ModelVersion
from app.db.models.user import User
