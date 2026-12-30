"""Customer follow-up draft table for P3."""
from alembic import op
import sqlalchemy as sa
from app.db.models import FollowUpTask

revision = '013'
down_revision = '012'


def upgrade():
    bind = op.get_bind()
    FollowUpTask.__table__.create(bind, checkfirst=True)
    op.create_index('ix_follow_up_store_status', 'follow_up_tasks', ['store', 'status'])
    op.create_index('ix_follow_up_store_customer', 'follow_up_tasks', ['store', 'customer'])


def downgrade():
    bind = op.get_bind()
    if bind.scalar(sa.text('SELECT count(*) FROM follow_up_tasks')):
        raise RuntimeError('Follow-up rows exist; restore a verified backup before downgrade.')
    op.drop_table('follow_up_tasks')
