"""add model_versions, task_photos, expand tasks

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-05-11 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # model_versions table
    op.create_table(
        'model_versions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('weights_path', sa.String(1024), nullable=False),
        sa.Column('status', sa.String(20), server_default='training', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('source_model', sa.String(100), nullable=True),
        sa.Column('metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name'),
    )
    op.create_index(op.f('ix_model_versions_name'), 'model_versions', ['name'], unique=True)

    # task_photos table
    op.create_table(
        'task_photos',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('task_id', sa.Integer(), nullable=False),
        sa.Column('file_path', sa.String(1024), nullable=False),
        sa.Column('original_name', sa.String(255), nullable=False),
        sa.Column('auto_detections', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('cvat_image_id', sa.String(100), nullable=True),
        sa.Column('inference_time_sec', sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )

    # Expand tasks table
    op.add_column('tasks', sa.Column('model_version_id', sa.Integer(), nullable=True))
    op.add_column('tasks', sa.Column('cvat_task_id', sa.String(255), nullable=True))
    op.add_column('tasks', sa.Column('task_size', sa.Integer(), server_default='0', nullable=False))
    op.alter_column('tasks', 'image_path', existing_type=sa.String(1024), nullable=True)
    op.create_foreign_key('fk_tasks_model_version_id', 'tasks', 'model_versions', ['model_version_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint('fk_tasks_model_version_id', 'tasks', type_='foreignkey')
    op.drop_column('tasks', 'task_size')
    op.drop_column('tasks', 'cvat_task_id')
    op.drop_column('tasks', 'model_version_id')
    op.drop_table('task_photos')
    op.drop_index(op.f('ix_model_versions_name'), table_name='model_versions')
    op.drop_table('model_versions')
