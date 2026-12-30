"""Account registration and local-only leased delivery queue."""
from alembic import op
import sqlalchemy as sa
revision='003'
down_revision='002'

def upgrade():
    op.create_table('publisher_executors',sa.Column('id',sa.String(),primary_key=True),sa.Column('store',sa.String(),sa.ForeignKey('stores.id'),nullable=False),sa.Column('name',sa.String(),nullable=False),sa.Column('token_hash',sa.String(),nullable=False),sa.Column('version',sa.Integer(),nullable=False),sa.Column('enabled',sa.Boolean(),nullable=False),sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False),sa.Column('last_seen',sa.DateTime(timezone=True)))
    op.create_table('publisher_accounts',sa.Column('id',sa.String(),primary_key=True),sa.Column('store',sa.String(),sa.ForeignKey('stores.id'),nullable=False),sa.Column('channel',sa.String(),nullable=False),sa.Column('label',sa.String(),nullable=False),sa.Column('executor',sa.String(),sa.ForeignKey('publisher_executors.id'),nullable=False),sa.Column('version',sa.Integer(),nullable=False),sa.Column('enabled',sa.Boolean(),nullable=False),sa.Column('status',sa.String(),nullable=False),sa.UniqueConstraint('store','channel','label'))
    op.create_table('publisher_deliveries',sa.Column('id',sa.String(),primary_key=True),sa.Column('job',sa.String(),sa.ForeignKey('publish_jobs.id'),nullable=False),sa.Column('channel',sa.String(),nullable=False),sa.Column('account',sa.String(),sa.ForeignKey('publisher_accounts.id'),nullable=False),sa.Column('executor',sa.String(),sa.ForeignKey('publisher_executors.id'),nullable=False),sa.Column('account_version',sa.Integer(),nullable=False),sa.Column('executor_version',sa.Integer(),nullable=False),sa.Column('state',sa.String(),nullable=False),sa.Column('version',sa.Integer(),nullable=False),sa.Column('lease_id',sa.String()),sa.Column('lease_until',sa.DateTime(timezone=True)),sa.Column('attempt',sa.Integer(),nullable=False),sa.Column('result',sa.JSON(),nullable=False),sa.UniqueConstraint('job','channel'))

def downgrade():
    for name in ('publisher_deliveries','publisher_accounts','publisher_executors'):op.drop_table(name)
