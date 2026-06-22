"""add cvat_user_id to users

Revision ID: 4080d92e5f3a
Revises: 3070c81d4e2f
Create Date: 2026-05-15
"""
from alembic import op
import sqlalchemy as sa


revision = '4080d92e5f3a'
down_revision = '3070c81d4e2f'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('cvat_user_id', sa.Integer(), nullable=True))


def downgrade():
    op.drop_column('users', 'cvat_user_id')
