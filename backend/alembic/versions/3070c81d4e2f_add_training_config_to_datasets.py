"""add_training_config_to_datasets

Revision ID: 3070c81d4e2f
Revises: 2069b90268fe
Create Date: 2026-05-12 18:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '3070c81d4e2f'
down_revision: Union[str, None] = '2069b90268fe'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('training_datasets',
        sa.Column('model_name', sa.String(100), nullable=True)
    )
    op.add_column('training_datasets',
        sa.Column('source_model_name', sa.String(100), nullable=True)
    )
    op.add_column('training_datasets',
        sa.Column('train_split', sa.Float(), server_default='0.8', nullable=False)
    )
    op.add_column('training_datasets',
        sa.Column('test_split', sa.Float(), server_default='0.1', nullable=False)
    )
    op.add_column('training_datasets',
        sa.Column('val_split', sa.Float(), server_default='0.1', nullable=False)
    )
    op.add_column('training_datasets',
        sa.Column('epochs', sa.Integer(), server_default='20', nullable=False)
    )
    op.add_column('training_datasets',
        sa.Column('image_size', sa.Integer(), server_default='640', nullable=False)
    )
    op.add_column('training_datasets',
        sa.Column('frames_per_task', sa.Integer(), server_default='200', nullable=False)
    )
    op.add_column('training_datasets',
        sa.Column('status', sa.String(30), server_default='pending', nullable=False)
    )


def downgrade() -> None:
    op.drop_column('training_datasets', 'status')
    op.drop_column('training_datasets', 'frames_per_task')
    op.drop_column('training_datasets', 'image_size')
    op.drop_column('training_datasets', 'epochs')
    op.drop_column('training_datasets', 'val_split')
    op.drop_column('training_datasets', 'test_split')
    op.drop_column('training_datasets', 'train_split')
    op.drop_column('training_datasets', 'source_model_name')
    op.drop_column('training_datasets', 'model_name')
