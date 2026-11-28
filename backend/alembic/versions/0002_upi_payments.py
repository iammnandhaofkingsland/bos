"""UPI payments read from bank SMS and merchant-app notifications

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-26 09:30:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('payment_signals',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('business_id', sa.Uuid(), nullable=False),
    sa.Column('device_id', sa.Uuid(), nullable=True),
    sa.Column('source', sa.String(length=12), nullable=False),
    sa.Column('channel', sa.String(length=12), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('payer_name', sa.String(length=120), nullable=True),
    sa.Column('payer_vpa', sa.String(length=120), nullable=True),
    sa.Column('ref', sa.String(length=20), nullable=True),
    sa.Column('bank', sa.String(length=40), nullable=True),
    sa.Column('provider', sa.String(length=20), nullable=True),
    sa.Column('account_last4', sa.String(length=4), nullable=True),
    sa.Column('masked_text', sa.Text(), nullable=False),
    sa.Column('fingerprint', sa.String(length=32), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('verified', sa.Boolean(), nullable=False),
    sa.Column('matched_id', sa.Uuid(), nullable=True),
    sa.Column('kind', sa.String(length=12), nullable=True),
    sa.Column('party_id', sa.Uuid(), nullable=True),
    sa.Column('command_id', sa.Uuid(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('business_id', 'fingerprint', name='uq_payment_fp')
    )
    op.create_index('ix_paysig_business_received', 'payment_signals', ['business_id', 'received_at'], unique=False)
    op.create_index(op.f('ix_payment_signals_business_id'), 'payment_signals', ['business_id'], unique=False)
    op.create_index(op.f('ix_payment_signals_ref'), 'payment_signals', ['ref'], unique=False)
    op.create_index(op.f('ix_payment_signals_created_at'), 'payment_signals', ['created_at'], unique=False)
    op.create_table('payment_devices',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('business_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('kind', sa.String(length=12), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    op.create_index(op.f('ix_payment_devices_business_id'), 'payment_devices', ['business_id'], unique=False)
    op.create_index(op.f('ix_payment_devices_created_at'), 'payment_devices', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_table('payment_devices')
    op.drop_table('payment_signals')
