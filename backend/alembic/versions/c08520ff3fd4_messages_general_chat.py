"""messages_general_chat

Revision ID: c08520ff3fd4
Revises: 15ce6c1c9f4f
Create Date: 2026-04-20 00:01:49.926939

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


revision = 'c08520ff3fd4'
down_revision = '15ce6c1c9f4f'
branch_labels = None
depends_on = None


def upgrade():
    # document_id nullable yap
    op.alter_column('messages', 'document_id', nullable=True)

    # partnership_id ekle (genel sohbet için)
    op.add_column('messages', sa.Column(
        'partnership_id', UUID(as_uuid=True),
        sa.ForeignKey('partnerships.id'), nullable=True
    ))

    # is_read ekle
    op.add_column('messages', sa.Column(
        'is_read', sa.Boolean(), nullable=False, server_default='false'
    ))

    # partnership index
    op.create_index(
        'ix_messages_partnership_created',
        'messages', ['partnership_id', 'created_at']
    )


def downgrade():
    op.drop_index('ix_messages_partnership_created', table_name='messages')
    op.drop_column('messages', 'is_read')
    op.drop_column('messages', 'partnership_id')
    op.alter_column('messages', 'document_id', nullable=False)
