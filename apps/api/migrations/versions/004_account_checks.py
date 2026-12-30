"""Time-bound, explicitly consented account observations and manual checks."""
from alembic import op
import sqlalchemy as sa
revision='004'
down_revision='003'

def upgrade():
    op.create_table('publisher_account_checks',sa.Column('id',sa.String(),primary_key=True),sa.Column('account',sa.String(),sa.ForeignKey('publisher_accounts.id'),nullable=False),sa.Column('store',sa.String(),sa.ForeignKey('stores.id'),nullable=False),sa.Column('requester',sa.String(),sa.ForeignKey('people.id'),nullable=False),sa.Column('executor',sa.String(),sa.ForeignKey('publisher_executors.id'),nullable=False),sa.Column('account_version',sa.Integer(),nullable=False),sa.Column('executor_version',sa.Integer(),nullable=False),sa.Column('expected_identity',sa.String(),nullable=False),sa.Column('identity_kind',sa.String(),nullable=False),sa.Column('state',sa.String(),nullable=False),sa.Column('lease_id',sa.String()),sa.Column('expires',sa.DateTime(timezone=True),nullable=False),sa.Column('valid_until',sa.DateTime(timezone=True)),sa.Column('observations',sa.JSON(),nullable=False),sa.Column('evidence_path',sa.String()))

def downgrade():op.drop_table('publisher_account_checks')
