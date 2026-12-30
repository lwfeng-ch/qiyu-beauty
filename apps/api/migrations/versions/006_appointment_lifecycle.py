"""Preserve appointment identity while changing schedule or operational status."""
from alembic import op
import sqlalchemy as sa
from app.db.models import AppointmentChange

revision = '006'
down_revision = '005'


def exclusions(active_only):
    for resource in ('bed', 'staff', 'customer'):
        op.execute(f'ALTER TABLE appointments DROP CONSTRAINT IF EXISTS no_overlap_{resource}')
        predicate = " WHERE (status <> 'cancelled')" if active_only else ''
        op.execute(f"ALTER TABLE appointments ADD CONSTRAINT no_overlap_{resource} EXCLUDE USING gist "
                   f"(store WITH =, {resource} WITH =, tstzrange(start, \"end\", '[)') WITH &&){predicate}")


def upgrade():
    # 001 uses current model metadata on a fresh database; existing 005 databases lack these columns.
    op.execute("ALTER TABLE appointments ADD COLUMN IF NOT EXISTS status varchar NOT NULL DEFAULT 'scheduled'")
    op.execute('ALTER TABLE appointments ADD COLUMN IF NOT EXISTS revision integer NOT NULL DEFAULT 1')
    existing = {x['name'] for x in sa.inspect(op.get_bind()).get_check_constraints('appointments')}
    if 'appointment_status' not in existing:
        op.create_check_constraint('appointment_status', 'appointments', "status IN ('scheduled','arrived','cancelled')")
    if 'appointment_revision' not in existing:
        op.create_check_constraint('appointment_revision', 'appointments', 'revision > 0')
    AppointmentChange.__table__.create(op.get_bind(), checkfirst=True)
    exclusions(True)


def downgrade():
    bind = op.get_bind()
    if bind.scalar(sa.text('SELECT count(*) FROM appointment_changes')) or bind.scalar(
            sa.text("SELECT count(*) FROM appointments WHERE status <> 'scheduled' OR revision <> 1")):
        raise RuntimeError('Lifecycle history exists; restore a verified backup instead of dropping history.')
    op.drop_table('appointment_changes')
    exclusions(False)
    op.drop_constraint('appointment_status', 'appointments')
    op.drop_constraint('appointment_revision', 'appointments')
    op.drop_column('appointments', 'status')
    op.drop_column('appointments', 'revision')
