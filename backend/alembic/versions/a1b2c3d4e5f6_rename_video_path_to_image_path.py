"""rename tasks.video_path to tasks.image_path

Revision ID: a1b2c3d4e5f6
Revises: 54871f33b440
Create Date: 2026-05-10 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '54871f33b440'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column('tasks', 'video_path', new_column_name='image_path')


def downgrade() -> None:
    op.alter_column('tasks', 'image_path', new_column_name='video_path')
