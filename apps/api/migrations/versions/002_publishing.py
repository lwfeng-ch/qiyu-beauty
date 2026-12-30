"""Isolated publishing domain; no changes to existing appointment records."""
from alembic import op
from app.db import Base
from app.db import publishing
revision='002'
down_revision='001'
TABLES=('publish_scopes','publish_grants','publish_assets','publish_works','publish_reviews','publish_jobs','publish_requests')

def upgrade():
    Base.metadata.create_all(op.get_bind(),tables=[Base.metadata.tables[n] for n in TABLES])

def downgrade():
    Base.metadata.drop_all(op.get_bind(),tables=[Base.metadata.tables[n] for n in TABLES])
