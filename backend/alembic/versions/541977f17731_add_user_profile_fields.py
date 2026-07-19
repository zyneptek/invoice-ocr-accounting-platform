"""add_user_profile_fields

Revision ID: 541977f17731
Revises: 59472bf09957
Create Date: 2026-05-04 10:09:04.489931

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '541977f17731'
down_revision = '59472bf09957'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('phone', sa.String(), nullable=True))
    op.add_column('users', sa.Column('address', sa.String(), nullable=True))
    op.add_column('users', sa.Column('tax_number', sa.String(), nullable=True))
    op.add_column('users', sa.Column('company_name', sa.String(), nullable=True))
    op.add_column('users', sa.Column('bio', sa.String(), nullable=True))


def downgrade():
    op.drop_column('users', 'bio')
    op.drop_column('users', 'company_name')
    op.drop_column('users', 'tax_number')
    op.drop_column('users', 'address')
    op.drop_column('users', 'phone')
    op.create_table('manual_entries',
    sa.Column('id', sa.UUID(), autoincrement=False, nullable=False),
    sa.Column('freelancer_id', sa.UUID(), autoincrement=False, nullable=False),
    sa.Column('accountant_id', sa.UUID(), autoincrement=False, nullable=False),
    sa.Column('related_document_id', sa.UUID(), autoincrement=False, nullable=True),
    sa.Column('entry_type', sa.VARCHAR(), autoincrement=False, nullable=False),
    sa.Column('debit_account', sa.VARCHAR(), autoincrement=False, nullable=True),
    sa.Column('credit_account', sa.VARCHAR(), autoincrement=False, nullable=True),
    sa.Column('amount', sa.DOUBLE_PRECISION(precision=53), autoincrement=False, nullable=False),
    sa.Column('description', sa.VARCHAR(), autoincrement=False, nullable=False),
    sa.Column('period', sa.VARCHAR(), autoincrement=False, nullable=False),
    sa.Column('total_months', sa.INTEGER(), autoincrement=False, nullable=True),
    sa.Column('month_index', sa.INTEGER(), autoincrement=False, nullable=True),
    sa.Column('created_at', postgresql.TIMESTAMP(), server_default=sa.text('now()'), autoincrement=False, nullable=True),
    sa.ForeignKeyConstraint(['accountant_id'], ['users.id'], name='manual_entries_accountant_id_fkey'),
    sa.ForeignKeyConstraint(['freelancer_id'], ['users.id'], name='manual_entries_freelancer_id_fkey'),
    sa.ForeignKeyConstraint(['related_document_id'], ['documents.id'], name='manual_entries_related_document_id_fkey'),
    sa.PrimaryKeyConstraint('id', name='manual_entries_pkey')
    )
    op.create_index('ix_manual_entries_period', 'manual_entries', ['period'], unique=False)
    op.create_index('ix_manual_entries_freelancer', 'manual_entries', ['freelancer_id'], unique=False)
    # ### end Alembic commands ###
