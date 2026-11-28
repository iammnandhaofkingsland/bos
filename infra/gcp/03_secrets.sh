#!/usr/bin/env bash
# Creates JWT_SECRET (random) and asks for the optional API keys. Values are read without echoing.
set -euo pipefail
source "$(dirname "$0")/env.sh"

put() {  # put NAME VALUE
  if gcloud secrets describe "$1" >/dev/null 2>&1; then
    printf '%s' "$2" | gcloud secrets versions add "$1" --data-file=- >/dev/null
  else
    printf '%s' "$2" | gcloud secrets create "$1" --replication-policy automatic --data-file=- >/dev/null
  fi
  echo "  stored $1"
}

gcloud secrets describe JWT_SECRET >/dev/null 2>&1 || put JWT_SECRET "$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
# CRON_KEY: Cloud Scheduler sends it in the X-Cron-Key header to prepare GST returns each month (random)
gcloud secrets describe CRON_KEY >/dev/null 2>&1 || put CRON_KEY "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"

# TWOFACTOR_API_KEY: lets any Indian mobile number receive its sign-in code by SMS (2factor.in)
# GSP_API_KEY / GSP_API_SECRET: from your GST Suvidha Provider contract. Leave empty to keep GST filing in
# practice mode (nothing reaches the GST portal).
for name in ANTHROPIC_API_KEY SARVAM_API_KEY TWOFACTOR_API_KEY GSP_API_KEY GSP_API_SECRET; do
  read -r -s -p "$name (press Enter to skip): " value; echo
  if [ -n "$value" ]; then put "$name" "$value"; fi
  unset value
done
echo "done. next: ./04_deploy.sh"
