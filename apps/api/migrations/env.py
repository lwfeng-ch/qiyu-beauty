from alembic import context
from app.db import engine, Base
from app.db import models, operations
from app.db import publishing
from app.db import publisher_queue
from app.db import account_checks
from app.db import manual_publishing
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
