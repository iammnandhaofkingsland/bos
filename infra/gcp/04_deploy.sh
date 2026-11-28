#!/usr/bin/env bash
# Builds the image with Cloud Build and deploys it to Cloud Run with Cloud SQL and secrets attached.
#   ./04_deploy.sh            demo profile: 1 always-warm instance, no Redis needed
#   PROFILE=prod ./04_deploy.sh   autoscaling profile: needs Memorystore (06_redis_optional.sh) first
set -euo pipefail
source "$(dirname "$0")/env.sh"
cd "$(dirname "$0")/../../backend"

TAG="${TAG:-$(git rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)}"
echo "== building $IMAGE:$TAG"
gcloud builds submit --tag "$IMAGE:$TAG" .

SECRETS="DATABASE_URL=DATABASE_URL:latest,JWT_SECRET=JWT_SECRET:latest"
for opt in ANTHROPIC_API_KEY SARVAM_API_KEY REDIS_URL TWOFACTOR_API_KEY CRON_KEY GSP_API_KEY GSP_API_SECRET; do
  if gcloud secrets describe "$opt" >/dev/null 2>&1; then SECRETS="$SECRETS,$opt=$opt:latest"; fi
done

ENV_VARS="ENV=prod,DEMO_MODE=${DEMO_MODE:-true},GCP_PROJECT=$PROJECT_ID,RUN_MIGRATIONS=1"
if gcloud secrets describe SARVAM_API_KEY >/dev/null 2>&1; then ENV_VARS="$ENV_VARS,STT_PROVIDER=sarvam,TTS_PROVIDER=sarvam"; fi
# Sign-in for any live number: real SMS when a 2Factor key is stored; otherwise test mode (the code is shown on
# the sign-in screen and the screen says so). Set OTP_ON_SCREEN=never to switch test mode off.
if gcloud secrets describe TWOFACTOR_API_KEY >/dev/null 2>&1; then
  ENV_VARS="$ENV_VARS,SMS_PROVIDER=2factor,OTP_ON_SCREEN=${OTP_ON_SCREEN:-never}"
else
  ENV_VARS="$ENV_VARS,OTP_ON_SCREEN=${OTP_ON_SCREEN:-always}"
  echo "NOTE  No TWOFACTOR_API_KEY secret: new sign-ups run in test mode (the code is shown on screen)."
fi

# GST filing: practice mode unless the GSP keys and base URL are present.
if gcloud secrets describe GSP_API_KEY >/dev/null 2>&1 && [ -n "${GSP_BASE_URL:-}" ]; then
  ENV_VARS="$ENV_VARS,GST_PROVIDER=gsp,GSP_BASE_URL=$GSP_BASE_URL"
else
  ENV_VARS="$ENV_VARS,GST_PROVIDER=sandbox"
  echo "NOTE  GST filing runs in practice mode (no GSP_API_KEY secret or GSP_BASE_URL)."
fi

EXTRA=(--min-instances 1 --max-instances 1)        # one instance: OTPs and cache live in memory safely
if [ "${PROFILE:-demo}" = "prod" ]; then
  EXTRA=(--min-instances 1 --max-instances 20 --network default --subnet default --vpc-egress private-ranges-only)
fi

echo "== deploying $SERVICE"
gcloud run deploy "$SERVICE" --image "$IMAGE:$TAG" --region "$REGION" \
  --service-account "$RUN_SA@$PROJECT_ID.iam.gserviceaccount.com" \
  --add-cloudsql-instances "$SQL_CONN" \
  --set-secrets "$SECRETS" --set-env-vars "$ENV_VARS" \
  --cpu 1 --memory 1Gi --concurrency 80 --timeout 60 --cpu-boost \
  --allow-unauthenticated "${EXTRA[@]}"

URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)')"
echo
echo "BOS is live:   $URL/app"
echo "Health:        $(curl -s "$URL/readyz" || true)"
echo "Mobile build:  flutter build apk --release --dart-define=BOS_API=$URL"
