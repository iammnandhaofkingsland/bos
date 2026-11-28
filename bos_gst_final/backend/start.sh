#!/bin/sh
# Container entry point: optional migrations (guarded by a Postgres advisory lock), then the API.
set -e
if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
  echo "running database migrations"
  alembic upgrade head
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8080}" --proxy-headers --forwarded-allow-ips='*' \
  --workers "${WEB_CONCURRENCY:-1}" --timeout-keep-alive 30
