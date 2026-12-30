"""Append-only, explicitly user-reported publication records."""
from alembic import op
import sqlalchemy as sa

revision = '005'
down_revision = '004'


def upgrade():
    op.create_table(
        'manual_publish_receipts',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('job', sa.String(), sa.ForeignKey('publish_jobs.id'), nullable=False),
        sa.Column('store', sa.String(), sa.ForeignKey('stores.id'), nullable=False),
        sa.Column('actor', sa.String(), sa.ForeignKey('people.id'), nullable=False),
        sa.Column('channel', sa.String(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('request_key', sa.String(), nullable=False),
        sa.Column('fingerprint', sa.String(), nullable=False),
        sa.Column('state', sa.String(), nullable=False),
        sa.Column('url', sa.String(), nullable=False),
        sa.Column('note', sa.String(), nullable=False),
        sa.Column('created', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('job', 'channel', 'revision'),
        sa.UniqueConstraint('store', 'actor', 'request_key'),
    )


def downgrade():
    op.drop_table('manual_publish_receipts')
