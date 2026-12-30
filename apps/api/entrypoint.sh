#!/usr/bin/env sh
set -eu

python - <<'PY'
import time
from sqlalchemy import text
from app.db import engine
for attempt in range(80):
    try:
        with engine.connect() as c:
            c.execute(text('select 1'))
        print('database ready')
        break
    except Exception:
        time.sleep(2)
else:
    raise SystemExit('database not ready')
PY

python -m alembic upgrade head
if [ "${SEED_BASE:-true}" = "true" ]; then
  python -m app.db.seed
  python -m app.db.checkpoints
fi
if [ "${SEED_DEMO:-true}" = "true" ]; then
  python -m app.db.demo
  python -m app.db.access_demo
  python -m app.db.accounts_demo
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
