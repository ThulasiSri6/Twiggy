#!/bin/sh
set -eu

# Railway mounts volumes at runtime, not during build or pre-deploy.
if [ "${RAILWAY_VOLUME_MOUNT_PATH:-}" != /data ]; then
    echo "Attach a Railway volume at /data before starting." >&2
    exit 1
fi
PORT="${PORT:-8000}"
export DATABASE_URL=sqlite:////data/twiggy.db
export GENIE_MCP_URL="http://127.0.0.1:${PORT}/mcp"
export MCP_ALLOWED_HOSTS="127.0.0.1:${PORT},localhost:${PORT}${RAILWAY_PUBLIC_DOMAIN:+,${RAILWAY_PUBLIC_DOMAIN}}"
export MCP_ALLOWED_ORIGINS="${RAILWAY_PUBLIC_DOMAIN:+https://${RAILWAY_PUBLIC_DOMAIN}}"

alembic upgrade head
python -m scripts.seed
exec uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1 --no-access-log
