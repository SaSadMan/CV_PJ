from datetime import datetime

from sqlalchemy import func, Integer, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Annotation(Base):
    __tablename__ = "annotations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"))
    expert_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    raw_xml: Mapped[str | None] = mapped_column(Text)
    raw_json: Mapped[str | None] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    task: Mapped["Task"] = relationship("Task", back_populates="annotations")
    expert: Mapped["User"] = relationship("User")


from app.db.models.task import Task
from app.db.models.user import User
