"""One GST invoice number per business: a unique index on transactions(business_id, invoice_no)

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-27 10:00:00

If an older database already holds repeated numbers (possible before the lock fix), the later copies are
renumbered with a "-D<n>" suffix first so the index can be built; nothing else changes.
"""
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        WITH d AS (
            SELECT id, ROW_NUMBER() OVER (PARTITION BY business_id, invoice_no ORDER BY created_at, id) AS n
            FROM transactions WHERE invoice_no IS NOT NULL
        )
        UPDATE transactions t SET invoice_no = LEFT(t.invoice_no, 12) || '-D' || (d.n - 1)
        FROM d WHERE t.id = d.id AND d.n > 1
    """)
    op.create_index('uq_txn_business_invoice', 'transactions', ['business_id', 'invoice_no'], unique=True)


def downgrade() -> None:
    op.drop_index('uq_txn_business_invoice', table_name='transactions')
