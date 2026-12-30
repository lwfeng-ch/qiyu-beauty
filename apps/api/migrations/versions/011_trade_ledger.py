"""Store trade ledger: orders, payments, refunds and reconciliation reports (P2a)."""
from alembic import op
import sqlalchemy as sa
from app.db.models import LedgerOrder, LedgerPayment, LedgerRefund, LedgerReconciliation

revision = '011'
down_revision = '010'

TABLES = ('ledger_orders', 'ledger_payments', 'ledger_refunds', 'ledger_reconciliations')
MODELS = (LedgerOrder, LedgerPayment, LedgerRefund, LedgerReconciliation)


def upgrade():
    bind = op.get_bind()
    for model in MODELS:
        model.__table__.create(bind, checkfirst=True)
    op.create_index('ix_ledger_orders_store_created', 'ledger_orders', ['store', 'created_at'])
    op.create_index('ix_ledger_payments_order', 'ledger_payments', ['order_id'])
    op.create_index('ix_ledger_refunds_order', 'ledger_refunds', ['order_id'])
    op.create_index('ix_ledger_reconciliations_store_created', 'ledger_reconciliations', ['store', 'created_at'])


def downgrade():
    bind = op.get_bind()
    counts = {name: bind.scalar(sa.text(f'SELECT count(*) FROM {name}')) for name in TABLES}
    if any(counts.values()):
        raise RuntimeError('Trade ledger rows exist; archive ledger data or restore a verified backup before downgrade.')
    for name in reversed(TABLES):
        op.drop_table(name)
