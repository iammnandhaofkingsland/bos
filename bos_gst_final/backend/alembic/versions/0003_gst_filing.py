"""GST: HSN and rate on items and sale lines, GSTIN on parties, invoice numbers, and prepared returns

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-26 14:30:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('items', sa.Column('hsn', sa.String(length=8), nullable=True))
    op.add_column('items', sa.Column('gst_rate', sa.Numeric(precision=5, scale=2), nullable=True))
    op.add_column('parties', sa.Column('gstin', sa.String(length=15), nullable=True))
    op.add_column('parties', sa.Column('state_code', sa.String(length=2), nullable=True))
    op.add_column('transactions', sa.Column('invoice_no', sa.String(length=16), nullable=True))
    op.add_column('transaction_lines', sa.Column('hsn', sa.String(length=8), nullable=True))
    op.add_column('transaction_lines', sa.Column('gst_rate', sa.Numeric(precision=5, scale=2), nullable=True))
    op.create_table('gst_returns',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('business_id', sa.Uuid(), nullable=False),
    sa.Column('form', sa.String(length=8), nullable=False),
    sa.Column('period', sa.String(length=8), nullable=False),
    sa.Column('gstin', sa.String(length=15), nullable=False),
    sa.Column('status', sa.String(length=14), nullable=False),
    sa.Column('payload', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('summary', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('issues', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('fingerprint', sa.String(length=64), nullable=False),
    sa.Column('due_on', sa.Date(), nullable=True),
    sa.Column('prepared_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('approved_by', sa.Uuid(), nullable=True),
    sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('approved_fingerprint', sa.String(length=64), nullable=True),
    sa.Column('provider', sa.String(length=20), nullable=True),
    sa.Column('provider_ref', sa.String(length=80), nullable=True),
    sa.Column('arn', sa.String(length=30), nullable=True),
    sa.Column('filed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('business_id', 'form', 'period', name='uq_gst_return')
    )
    op.create_index(op.f('ix_gst_returns_business_id'), 'gst_returns', ['business_id'], unique=False)
    op.create_index(op.f('ix_gst_returns_created_at'), 'gst_returns', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_table('gst_returns')
    op.drop_column('transaction_lines', 'gst_rate')
    op.drop_column('transaction_lines', 'hsn')
    op.drop_column('transactions', 'invoice_no')
    op.drop_column('parties', 'state_code')
    op.drop_column('parties', 'gstin')
    op.drop_column('items', 'gst_rate')
    op.drop_column('items', 'hsn')
