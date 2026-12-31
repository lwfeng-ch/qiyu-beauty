"""Scoped operations, linked appointment settlements and matched waitlists."""
from alembic import op
import sqlalchemy as sa

revision = '017'
down_revision = '016'


def _states(allowed):
    op.drop_constraint('waitlist_status', 'appointment_waitlist', type_='check')
    op.create_check_constraint('waitlist_status', 'appointment_waitlist', allowed)


def upgrade():
    op.create_table('operation_records',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('store', sa.String(), sa.ForeignKey('stores.id'), nullable=False),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('actor', sa.String(), sa.ForeignKey('people.id'), nullable=False),
        sa.Column('subject', sa.String(), nullable=True),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('data', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index('ix_operation_subject', 'operation_records', ['store', 'kind', 'subject'])
    op.create_index('ix_operation_state', 'operation_records', ['store', 'kind', 'status', 'created_at'])
    op.execute("""CREATE UNIQUE INDEX ux_ledger_appointment ON ledger_orders
                 (store, (data->>'appointmentId')) WHERE data->>'appointmentId' IS NOT NULL""")
    _states("status IN ('waiting','cancelled','matched')")


def downgrade():
    if op.get_bind().scalar(sa.text("""SELECT EXISTS (SELECT FROM operation_records)
            OR EXISTS (SELECT FROM ledger_orders WHERE data->>'appointmentId' IS NOT NULL)
            OR EXISTS (SELECT FROM appointment_waitlist WHERE status='matched')""")):
        raise RuntimeError('Operational data exists. Restore a verified backup before downgrading.')
    _states("status IN ('waiting','cancelled')")
    op.drop_index('ux_ledger_appointment', table_name='ledger_orders')
    op.drop_table('operation_records')
