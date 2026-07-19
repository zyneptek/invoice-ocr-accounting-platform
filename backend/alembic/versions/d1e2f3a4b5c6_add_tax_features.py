"""add_tax_features

Revision ID: d1e2f3a4b5c6
Revises: c08520ff3fd4
Create Date: 2026-05-16

"""
from alembic import op
import sqlalchemy as sa


revision = 'd1e2f3a4b5c6'
down_revision = '8b3c2a1d9e0f'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('accounting_entries', sa.Column(
        'is_foreign', sa.Boolean(), nullable=False, server_default='false'
    ))
    op.add_column('users', sa.Column('birth_date', sa.Date(), nullable=True))
    op.add_column('users', sa.Column('freelancer_start_date', sa.Date(), nullable=True))


def downgrade():
    op.drop_column('users', 'freelancer_start_date')
    op.drop_column('users', 'birth_date')
    op.drop_column('accounting_entries', 'is_foreign')
