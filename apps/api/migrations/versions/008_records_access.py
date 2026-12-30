"""Append-only published corrections and scoped operational access reviews."""
from alembic import op
import sqlalchemy as sa
from app.db.models import AccessReview, CareCorrectionReview

revision = '008'
down_revision = '007'


def upgrade():
    op.execute('ALTER TABLE people ADD COLUMN IF NOT EXISTS can_manage_access boolean NOT NULL DEFAULT false')
    op.execute('ALTER TABLE people ADD COLUMN IF NOT EXISTS access_revision integer NOT NULL DEFAULT 1')
    op.execute("ALTER TABLE care_records ADD COLUMN IF NOT EXISTS correction_reason varchar NOT NULL DEFAULT ''")
    op.execute('ALTER TABLE care_records ADD COLUMN IF NOT EXISTS supersedes varchar')
    fks = sa.inspect(op.get_bind()).get_foreign_keys('care_records')
    if not any(fk['constrained_columns'] == ['supersedes'] for fk in fks):
        op.create_foreign_key('care_records_supersedes_fkey','care_records','care_records',['supersedes'],['id'])
    CareCorrectionReview.__table__.create(op.get_bind(), checkfirst=True)
    AccessReview.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    bind = op.get_bind()
    checks = ["SELECT count(*) FROM people WHERE can_manage_access OR access_revision <> 1",
              "SELECT count(*) FROM care_records WHERE supersedes IS NOT NULL OR correction_reason <> ''",
              'SELECT count(*) FROM care_correction_reviews', 'SELECT count(*) FROM access_reviews']
    if any(bind.scalar(sa.text(query)) for query in checks):
        raise RuntimeError('Access or correction history exists; restore a verified backup instead.')
    op.drop_table('access_reviews');op.drop_table('care_correction_reviews')
    for fk in sa.inspect(bind).get_foreign_keys('care_records'):
        if fk['constrained_columns'] == ['supersedes']:
            op.drop_constraint(fk['name'],'care_records',type_='foreignkey')
    op.drop_column('care_records','supersedes');op.drop_column('care_records','correction_reason')
    op.drop_column('people','access_revision');op.drop_column('people','can_manage_access')
