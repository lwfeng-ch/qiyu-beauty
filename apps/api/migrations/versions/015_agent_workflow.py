"""Rule agent profiles, workflow canvases and deterministic runs for P5."""
from alembic import op
import sqlalchemy as sa
from app.db.models import AgentProfile, Workflow, WorkflowRun

revision = '015'
down_revision = '014'
TABLES = ('workflow_runs', 'workflows', 'agent_profiles')
MODELS = (AgentProfile, Workflow, WorkflowRun)


def upgrade():
    bind = op.get_bind()
    for model in MODELS:
        model.__table__.create(bind, checkfirst=True)
    op.create_index('ix_agent_profile_store_status', 'agent_profiles', ['store', 'status'])
    op.create_index('ix_workflow_store_status', 'workflows', ['store', 'status'])
    op.create_index('ix_workflow_run_store_workflow', 'workflow_runs', ['store', 'workflow_id'])


def downgrade():
    bind = op.get_bind()
    counts = {name: bind.scalar(sa.text(f'SELECT count(*) FROM {name}')) for name in TABLES}
    if any(counts.values()):
        raise RuntimeError('Agent/workflow rows exist; restore a verified backup before downgrade.')
    for name in TABLES:
        op.drop_table(name)
