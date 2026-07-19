"""add_invoice_name_to_users

Revision ID: 8b3c2a1d9e0f
Revises: 4407e4eba0cf
Create Date: 2026-05-07 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '8b3c2a1d9e0f'
down_revision = '4407e4eba0cf'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('invoice_name', sa.String(), nullable=True))


def downgrade():
    op.drop_column('users', 'invoice_name')
