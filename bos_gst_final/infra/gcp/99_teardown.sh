#!/usr/bin/env bash
# Deletes everything the other scripts created, so nothing keeps billing after the hackathon.
set -euo pipefail
source "$(dirname "$0")/env.sh"
read -r -p "Delete BOS from project $PROJECT_ID (Cloud Run, Cloud SQL with all data, Redis, secrets, images)? Type DELETE: " ok
[ "$ok" = "DELETE" ] || { echo "cancelled"; exit 1; }
gcloud run services delete "$SERVICE" --region "$REGION" --quiet || true
gcloud sql instances delete "$SQL_INSTANCE" --quiet || true
gcloud redis instances delete bos-cache --region "$REGION" --quiet || true
gcloud scheduler jobs delete bos-gst-monthly --location "$REGION" --quiet 2>/dev/null || true
for s in DATABASE_URL JWT_SECRET ANTHROPIC_API_KEY SARVAM_API_KEY REDIS_URL TWOFACTOR_API_KEY CRON_KEY GSP_API_KEY GSP_API_SECRET; do gcloud secrets delete "$s" --quiet || true; done
gcloud artifacts repositories delete "$REPO" --location "$REGION" --quiet || true
echo "done"
