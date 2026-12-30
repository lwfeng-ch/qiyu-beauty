"""Unified role mappings and people role codes for P1."""
from alembic import op
import sqlalchemy as sa
from app.db.models import RoleMapping

revision = '010'
down_revision = '009'


def upgrade():
    bind = op.get_bind()
    RoleMapping.__table__.create(bind, checkfirst=True)
    op.execute('ALTER TABLE people ADD COLUMN IF NOT EXISTS role_code varchar')
    fks = sa.inspect(bind).get_foreign_keys('people')
    if not any(fk['constrained_columns'] == ['role_code'] for fk in fks):
        op.create_foreign_key('people_role_code_fkey', 'people', 'role_mappings', ['role_code'], ['id'], ondelete='SET NULL')


def downgrade():
    bind = op.get_bind()
    checks = [
        'SELECT count(*) FROM people WHERE role_code IS NOT NULL',
        "SELECT count(*) FROM role_mappings WHERE COALESCE(data->>'default','false') <> 'true'",
    ]
    if any(bind.scalar(sa.text(query)) for query in checks):
        raise RuntimeError('Role mapping assignments or custom mappings exist; restore a verified backup instead.')
    for fk in sa.inspect(bind).get_foreign_keys('people'):
        if fk['constrained_columns'] == ['role_code']:
            op.drop_constraint(fk['name'], 'people', type_='foreignkey')
    op.drop_column('people', 'role_code')
    op.drop_table('role_mappings')
