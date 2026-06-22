"""add_training_datasets_table

Revision ID: 2069b90268fe
Revises: b2c3d4e5f6a7
Create Date: 2026-05-12 14:23:33.937977

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '2069b90268fe'
down_revision: Union[str, None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'training_datasets',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('mode', sa.String(20), nullable=False),
        sa.Column('dataset_path', sa.String(1024), nullable=True),
        sa.Column('yaml_path', sa.String(1024), nullable=True),
        sa.Column('class_names', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('total_images', sa.Integer(), server_default='0', nullable=False),
        sa.Column('train_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('val_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('ready', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('source_task_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )

    # Add training_dataset_id foreign key to model_versions
    op.add_column('model_versions',
        sa.Column('training_dataset_id', sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        'fk_model_versions_training_dataset_id',
        'model_versions', 'training_datasets',
        ['training_dataset_id'], ['id']
    )


def downgrade() -> None:
    op.drop_constraint('fk_model_versions_training_dataset_id', 'model_versions', type_='foreignkey')
    op.drop_column('model_versions', 'training_dataset_id')
    op.drop_table('training_datasets')
