#!/usr/bin/env bash
# Cloud SQL for PostgreSQL 16 plus the bos database and user. Writes DATABASE_URL into Secret Manager.
set -euo pipefail
source "$(dirname "$0")/env.sh"

if ! gcloud sql instances describe "$SQL_INSTANCE" >/dev/null 2>&1; then
  echo "== creating Cloud SQL instance $SQL_INSTANCE (5-10 minutes)"
  gcloud sql instances create "$SQL_INSTANCE" --database-version POSTGRES_16 --edition ENTERPRISE \
    --tier "$SQL_TIER" --region "$REGION" --storage-size 10 --storage-auto-increase \
    --backup-start-time 21:30 --availability-type zonal
fi
gcloud sql databases describe "$DB_NAME" --instance "$SQL_INSTANCE" >/dev/null 2>&1 || \
  gcloud sql databases create "$DB_NAME" --instance "$SQL_INSTANCE"

DB_PASS="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
if gcloud sql users list --instance "$SQL_INSTANCE" --format 'value(name)' | grep -qx "$DB_USER"; then
  gcloud sql users set-password "$DB_USER" --instance "$SQL_INSTANCE" --password "$DB_PASS"
else
  gcloud sql users create "$DB_USER" --instance "$SQL_INSTANCE" --password "$DB_PASS"
fi

# Cloud Run reaches Cloud SQL over a Unix socket mounted at /cloudsql/<connection name>
URL="postgresql+asyncpg://${DB_USER}:${DB_PASS}@/${DB_NAME}?host=/cloudsql/${SQL_CONN}"
if gcloud secrets describe DATABASE_URL >/dev/null 2>&1; then
  printf '%s' "$URL" | gcloud secrets versions add DATABASE_URL --data-file=-
else
  printf '%s' "$URL" | gcloud secrets create DATABASE_URL --replication-policy automatic --data-file=-
fi
unset DB_PASS URL
echo "done. The password lives only in Secret Manager (secret DATABASE_URL). next: ./03_secrets.sh"
