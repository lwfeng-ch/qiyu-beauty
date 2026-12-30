"""Dashboard configuration table for P6 analytics."""
from alembic import op
import sqlalchemy as sa
from app.db.models import Dashboard

revision = '016'
down_revision = '015'


def upgrade():
    bind = op.get_bind()
    Dashboard.__table__.create(bind, checkfirst=True)
    op.create_index('ix_dashboard_store_status', 'dashboards', ['store', 'status'])
    op.create_index('ix_dashboard_store_created', 'dashboards', ['store', 'created_at'])


def downgrade():
    bind = op.get_bind()
    if bind.scalar(sa.text('SELECT count(*) FROM dashboards')):
        raise RuntimeError('Dashboard rows exist; restore a verified backup before downgrade.')
    op.drop_table('dashboards')
