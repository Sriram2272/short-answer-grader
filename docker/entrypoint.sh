#!/bin/sh
# Apply database migrations, then serve. One worker: batch jobs run in-process (see docs/ARCHITECTURE.md).
set -eu

case "${DATABASE_URL:-}" in
  postgresql*) alembic upgrade head ;;
esac

exec uvicorn grader.api.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --workers 1 \
  --proxy-headers \
  --forwarded-allow-ips "*" \
  --no-server-header
