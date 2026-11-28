#!/usr/bin/env bash
# Creates a Cloud Scheduler job that asks BOS to prepare every shop's GST returns.
# It runs at 07:00 IST on the 1st, 5th and 9th of each month (so a late sale or a fix is picked up before
# the 11th). Preparing never files: every return still waits for the owner's approval and OTP.
set -euo pipefail
source "$(dirname "$0")/env.sh"
gcloud services enable cloudscheduler.googleapis.com >/dev/null
URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)')"
KEY="$(gcloud secrets versions access latest --secret CRON_KEY)"
JOB=bos-gst-monthly
ARGS=(--location "$REGION" --schedule "0 7 1,5,9 * *" --time-zone "Asia/Kolkata"
      --uri "$URL/v1/gst/cron" --http-method POST --headers "X-Cron-Key=$KEY" --attempt-deadline 300s)
if gcloud scheduler jobs describe "$JOB" --location "$REGION" >/dev/null 2>&1; then
  gcloud scheduler jobs update http "$JOB" "${ARGS[@]}" >/dev/null
else
  gcloud scheduler jobs create http "$JOB" "${ARGS[@]}" >/dev/null
fi
unset KEY
echo "Scheduler job $JOB is set. Try it now:  gcloud scheduler jobs run $JOB --location $REGION"
