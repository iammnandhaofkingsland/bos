#!/usr/bin/env bash
# Optional, for the autoscaling profile: Memorystore for Redis, reached from Cloud Run by Direct VPC egress.
set -euo pipefail
source "$(dirname "$0")/env.sh"
gcloud services enable redis.googleapis.com compute.googleapis.com
gcloud redis instances describe bos-cache --region "$REGION" >/dev/null 2>&1 || \
  gcloud redis instances create bos-cache --size 1 --region "$REGION" --redis-version redis_7_2 --network default
HOST="$(gcloud redis instances describe bos-cache --region "$REGION" --format 'value(host)')"
URL="redis://${HOST}:6379/0"
if gcloud secrets describe REDIS_URL >/dev/null 2>&1; then
  printf '%s' "$URL" | gcloud secrets versions add REDIS_URL --data-file=-
else
  printf '%s' "$URL" | gcloud secrets create REDIS_URL --replication-policy automatic --data-file=-
fi
echo "done. Deploy with:  PROFILE=prod ./04_deploy.sh"
