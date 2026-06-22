"""add class_names to tasks, expert_detections to task_photos, drop cvat columns

Revision ID: 5050a1b2c3d4
Revises:
Create Date: 2026-05-15
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "5050a1b2c3d4"
down_revision = "4080d92e5f3a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("class_names", JSONB, nullable=True))
    op.drop_column("tasks", "cvat_job_id")
    op.drop_column("tasks", "cvat_task_id")

    op.add_column("task_photos", sa.Column("expert_detections", JSONB, nullable=True))
    op.drop_column("task_photos", "cvat_image_id")


def downgrade() -> None:
    op.add_column(
        "task_photos",
        sa.Column("cvat_image_id", sa.String(100), nullable=True),
    )
    op.drop_column("task_photos", "expert_detections")

    op.add_column(
        "tasks",
        sa.Column("cvat_task_id", sa.String(255), nullable=True),
    )
    op.add_column(
        "tasks",
        sa.Column("cvat_job_id", sa.String(255), nullable=True),
    )
    op.drop_column("tasks", "class_names")
