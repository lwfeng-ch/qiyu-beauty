"""Versioned care drafts and atomic service completion."""
from alembic import op
import sqlalchemy as sa
from app.db.models import CareRecord

revision = '007'
down_revision = '006'


def replace_constraints(extended):
    states = "'scheduled','arrived','cancelled','in_service','completed'" if extended else "'scheduled','arrived','cancelled'"
    kinds = "'reschedule','cancel','arrive','start','finish'" if extended else "'reschedule','cancel','arrive'"
    op.drop_constraint('appointment_status', 'appointments')
    op.create_check_constraint('appointment_status', 'appointments', f'status IN ({states})')
    op.drop_constraint('appointment_change_kind', 'appointment_changes')
    op.create_check_constraint('appointment_change_kind', 'appointment_changes', f'kind IN ({kinds})')


def upgrade():
    # 001 and 006 use current metadata in a fresh install; existing databases need columns.
    op.execute('ALTER TABLE appointments ADD COLUMN IF NOT EXISTS service_started_at timestamptz')
    op.execute('ALTER TABLE appointments ADD COLUMN IF NOT EXISTS service_completed_at timestamptz')
    CareRecord.__table__.create(op.get_bind(), checkfirst=True)
    replace_constraints(True)
    op.create_check_constraint('service_time_order', 'appointments',
        "(service_completed_at IS NULL OR (service_started_at IS NOT NULL AND service_completed_at >= service_started_at)) "
        "AND (status NOT IN ('in_service','completed') OR service_started_at IS NOT NULL) "
        "AND (status <> 'completed' OR service_completed_at IS NOT NULL)")


def downgrade():
    bind = op.get_bind()
    if (bind.scalar(sa.text('SELECT count(*) FROM care_records'))
        or bind.scalar(sa.text("SELECT count(*) FROM appointment_changes WHERE kind IN ('start','finish')"))
        or bind.scalar(sa.text("SELECT count(*) FROM appointments WHERE status IN ('in_service','completed') "
                               'OR service_started_at IS NOT NULL OR service_completed_at IS NOT NULL'))):
        raise RuntimeError('Care history exists; restore a verified backup instead of dropping history.')
    op.drop_constraint('service_time_order', 'appointments')
    replace_constraints(False)
    op.drop_table('care_records')
    op.drop_column('appointments', 'service_completed_at')
    op.drop_column('appointments', 'service_started_at')
