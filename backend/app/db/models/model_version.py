from datetime import datetime

from sqlalchemy import func, Integer, String, Boolean, Text, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    weights_path: Mapped[str] = mapped_column(String(1024))
    status: Mapped[str] = mapped_column(String(20), default="training")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    source_model: Mapped[str | None] = mapped_column(String(100), default=None)
    training_dataset_id: Mapped[int | None] = mapped_column(ForeignKey("training_datasets.id"), default=None)
    metrics: Mapped[dict | None] = mapped_column(JSONB, default=None)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    training_dataset: Mapped["TrainingDataset | None"] = relationship(
        "TrainingDataset", back_populates="models"
    )


from app.db.models.training_dataset import TrainingDataset
