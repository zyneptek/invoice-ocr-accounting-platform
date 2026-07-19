"""doc_category and manual_entries

Revision ID: a1b2c3d4e5f6
Revises: 15ce6c1c9f4f
Create Date: 2026-05-03 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID
import uuid

revision = 'a1b2c3d4e5f6'
down_revision = '15ce6c1c9f4f'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('documents',
        sa.Column('doc_category', sa.String(), nullable=True)
    )

    op.create_table(
        'manual_entries',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('freelancer_id', UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('accountant_id', UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('related_document_id', UUID(as_uuid=True), sa.ForeignKey('documents.id'), nullable=True),
        sa.Column('entry_type', sa.String(), nullable=False),   # stopaj|amortisman|kdv_beyan|manuel
        sa.Column('debit_account', sa.String(), nullable=True),
        sa.Column('credit_account', sa.String(), nullable=True),
        sa.Column('amount', sa.Float(), nullable=False),
        sa.Column('description', sa.String(), nullable=False),
        sa.Column('period', sa.String(), nullable=False),       # YYYY-MM
        sa.Column('total_months', sa.Integer(), nullable=True), # amortisman için
        sa.Column('month_index', sa.Integer(), nullable=True),  # amortisman: 1..N
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()')),
    )

    op.create_index('ix_manual_entries_freelancer', 'manual_entries', ['freelancer_id'])
    op.create_index('ix_manual_entries_period', 'manual_entries', ['period'])


def downgrade():
    op.drop_index('ix_manual_entries_period', 'manual_entries')
    op.drop_index('ix_manual_entries_freelancer', 'manual_entries')
    op.drop_table('manual_entries')
    op.drop_column('documents', 'doc_category')
