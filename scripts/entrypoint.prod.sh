#!/usr/bin/env bash
set -euo pipefail

echo "[PRP Entrypoint] Starting Personal Resource Planner production container..."

# 1. Verify mandatory production environment variables
if [[ -z "${DATABASE_URL:-}" ]]; then
    echo "[PRP Entrypoint Fatal] DATABASE_URL is not set." >&2
    exit 1
fi

if [[ -z "${PRP_PROXY_SECRET:-}" || "${PRP_PROXY_SECRET}" == "change-me-to-a-secure-random-token-in-production" ]]; then
    echo "[PRP Entrypoint Fatal] PRP_PROXY_SECRET must be set to a strong secret in production." >&2
    exit 1
fi

if [[ -z "${INITIAL_ADMIN_SUBJECT:-}" ]]; then
    echo "[PRP Entrypoint Fatal] INITIAL_ADMIN_SUBJECT must be set to your verified Authentik subject/UID." >&2
    exit 1
fi

# 2. Wait for PostgreSQL readiness
echo "[PRP Entrypoint] Waiting for PostgreSQL database readiness..."
python - <<'PYEOF'
import os
import sys
import time
from sqlalchemy import create_engine, text

db_url = os.environ["DATABASE_URL"]
for attempt in range(1, 31):
    try:
        engine = create_engine(db_url)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print(f"[PRP Entrypoint] PostgreSQL connection verified on attempt {attempt}.")
        sys.exit(0)
    except Exception as exc:
        print(f"[PRP Entrypoint] Waiting for PostgreSQL (attempt {attempt}/30): {exc}")
        time.sleep(2)

print("[PRP Entrypoint Fatal] Could not connect to PostgreSQL after 30 attempts.", file=sys.stderr)
sys.exit(1)
PYEOF

# 3. Execute Alembic schema migrations
echo "[PRP Entrypoint] Applying Alembic database migrations (alembic upgrade head)..."
alembic upgrade head

# 4. Run idempotent production database bootstrap (Space, Roles, Initial OWNER, Immutability Triggers)
echo "[PRP Entrypoint] Executing idempotent production bootstrap..."
python scripts/bootstrap_prod.py

# 5. Start Gunicorn WSGI server
WORKERS="${GUNICORN_WORKERS:-4}"
THREADS="${GUNICORN_THREADS:-2}"
BIND_PORT="${PORT:-8000}"

echo "[PRP Entrypoint] Launching Gunicorn on 0.0.0.0:${BIND_PORT} (workers=${WORKERS}, threads=${THREADS})..."
exec gunicorn \
    --workers "${WORKERS}" \
    --threads "${THREADS}" \
    --bind "0.0.0.0:${BIND_PORT}" \
    --access-logfile - \
    --error-logfile - \
    --timeout 60 \
    "app:create_app()"
