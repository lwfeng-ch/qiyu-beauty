"""Independent password identities, staff state and scoped audit metadata."""
from alembic import op
import sqlalchemy as sa
from app.db.models import Account, PersonnelReview

revision='009'
down_revision='008'


def upgrade():
    op.execute('ALTER TABLE people ADD COLUMN IF NOT EXISTS active boolean NOT NULL DEFAULT true')
    op.execute('ALTER TABLE people ADD COLUMN IF NOT EXISTS auth_epoch integer NOT NULL DEFAULT 1')
    op.execute("ALTER TABLE logins ADD COLUMN IF NOT EXISTS kind varchar NOT NULL DEFAULT 'development'")
    op.execute('ALTER TABLE logins ADD COLUMN IF NOT EXISTS auth_epoch integer NOT NULL DEFAULT 1')
    op.execute('ALTER TABLE events ADD COLUMN IF NOT EXISTS store varchar')
    op.execute('ALTER TABLE events ADD COLUMN IF NOT EXISTS created_at timestamptz')
    fks=sa.inspect(op.get_bind()).get_foreign_keys('events')
    if not any(fk['constrained_columns']==['store'] for fk in fks):
        op.create_foreign_key('events_store_fkey','events','stores',['store'],['id'])
    # Legacy timestamps were not recorded and must remain unknown.
    op.execute('UPDATE events e SET store=p.store FROM people p WHERE e.actor=p.id AND e.store IS NULL')
    op.execute('CREATE INDEX IF NOT EXISTS events_store_created ON events(store,created_at)')
    Account.__table__.create(op.get_bind(),checkfirst=True)
    PersonnelReview.__table__.create(op.get_bind(),checkfirst=True)


def downgrade():
    bind=op.get_bind()
    checks=['SELECT count(*) FROM accounts','SELECT count(*) FROM personnel_reviews',
        'SELECT count(*) FROM people WHERE NOT active OR auth_epoch<>1',
        "SELECT count(*) FROM logins WHERE kind<>'development' OR auth_epoch<>1",
        'SELECT count(*) FROM events WHERE created_at IS NOT NULL']
    if any(bind.scalar(sa.text(q)) for q in checks):
        raise RuntimeError('Account or audit history exists; restore a verified backup instead.')
    op.drop_table('personnel_reviews');op.drop_table('accounts')
    op.drop_index('events_store_created',table_name='events')
    for fk in sa.inspect(bind).get_foreign_keys('events'):
        if fk['constrained_columns']==['store']:op.drop_constraint(fk['name'],'events',type_='foreignkey')
    op.drop_column('events','created_at');op.drop_column('events','store')
    op.drop_column('logins','auth_epoch');op.drop_column('logins','kind')
    op.drop_column('people','auth_epoch');op.drop_column('people','active')
