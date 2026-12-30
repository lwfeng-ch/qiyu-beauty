"""Appointment waitlist table for P2b schedule/waitlist hints."""
from alembic import op
import sqlalchemy as sa
from app.db.models import AppointmentWaitlist

revision = '012'
down_revision = '011'


def upgrade():
    bind = op.get_bind()
    AppointmentWaitlist.__table__.create(bind, checkfirst=True)
    op.create_index('ix_waitlist_store_date', 'appointment_waitlist', ['store', 'want_date'])
    op.create_index('ix_waitlist_store_status', 'appointment_waitlist', ['store', 'status'])
    op.create_index('ix_waitlist_store_customer', 'appointment_waitlist', ['store', 'customer'])


def downgrade():
    bind = op.get_bind()
    if bind.scalar(sa.text('SELECT count(*) FROM appointment_waitlist')):
        raise RuntimeError('Waitlist rows exist; restore a verified backup before downgrade.')
    op.drop_table('appointment_waitlist')
