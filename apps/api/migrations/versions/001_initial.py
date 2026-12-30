"""Initial persistent booking domain with database collision protection."""
from alembic import op
from app.db import Base
from app.db import models
revision = '001'
down_revision = None
ORIGINAL = ('stores','people','logins','services','tasks','quotes','reviews','appointments','receipts','events','messages')

def upgrade():
    Base.metadata.create_all(op.get_bind(), tables=[Base.metadata.tables[n] for n in ORIGINAL])
    op.execute('CREATE EXTENSION IF NOT EXISTS btree_gist')
    for resource in ('bed', 'staff', 'customer'):
        op.execute(f"ALTER TABLE appointments ADD CONSTRAINT no_overlap_{resource} EXCLUDE USING gist (store WITH =, {resource} WITH =, tstzrange(start, \"end\", '[)') WITH &&)")
    op.execute('ALTER TABLE appointments ADD CONSTRAINT positive_duration CHECK (\"end\" > start)')

def downgrade():
    Base.metadata.drop_all(op.get_bind(), tables=[Base.metadata.tables[n] for n in ORIGINAL])
