"""Marketing content, assets and manual publish records for P4."""
from alembic import op
import sqlalchemy as sa
from app.db.models import MarketingContent, MarketingAsset, PublishRecord

revision = '014'
down_revision = '013'
TABLES = ('publish_records', 'marketing_assets', 'marketing_contents')
MODELS = (MarketingContent, MarketingAsset, PublishRecord)


def upgrade():
    bind = op.get_bind()
    for model in MODELS:
        model.__table__.create(bind, checkfirst=True)
    op.create_index('ix_marketing_content_store_status', 'marketing_contents', ['store', 'status'])
    op.create_index('ix_marketing_content_store_created', 'marketing_contents', ['store', 'created_at'])
    op.create_index('ix_marketing_content_service', 'marketing_contents', ['service_id'])
    op.create_index('ix_marketing_asset_store_kind', 'marketing_assets', ['store', 'kind'])
    op.create_index('ix_publish_record_store_content', 'publish_records', ['store', 'content_id'])


def downgrade():
    bind = op.get_bind()
    counts = {name: bind.scalar(sa.text(f'SELECT count(*) FROM {name}')) for name in TABLES}
    if any(counts.values()):
        raise RuntimeError('Marketing rows exist; archive data or restore a verified backup before downgrade.')
    for name in TABLES:
        op.drop_table(name)
