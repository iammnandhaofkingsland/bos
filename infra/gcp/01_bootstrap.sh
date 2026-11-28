#!/usr/bin/env bash
# One-time project setup: APIs, the container registry and two least-privilege service accounts.
set -euo pipefail
source "$(dirname "$0")/env.sh"
gcloud config set project "$PROJECT_ID"

echo "== enabling APIs (takes a minute)"
gcloud services enable run.googleapis.com sqladmin.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com cloudbuild.googleapis.com iam.googleapis.com iamcredentials.googleapis.com \
  sts.googleapis.com texttospeech.googleapis.com compute.googleapis.com logging.googleapis.com

echo "== Artifact Registry repository $REPO"
gcloud artifacts repositories describe "$REPO" --location "$REGION" >/dev/null 2>&1 || \
  gcloud artifacts repositories create "$REPO" --repository-format docker --location "$REGION" \
    --description "BOS container images"

echo "== service accounts"
for sa in "$RUN_SA" "$DEPLOY_SA"; do
  gcloud iam service-accounts describe "$sa@$PROJECT_ID.iam.gserviceaccount.com" >/dev/null 2>&1 || \
    gcloud iam service-accounts create "$sa" --display-name "BOS $sa"
done
RUN_EMAIL="$RUN_SA@$PROJECT_ID.iam.gserviceaccount.com"
DEPLOY_EMAIL="$DEPLOY_SA@$PROJECT_ID.iam.gserviceaccount.com"

# the API needs: its database, its secrets, and (optionally) Text-to-Speech, nothing else
for role in roles/cloudsql.client roles/secretmanager.secretAccessor; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$RUN_EMAIL" --role "$role" --condition None >/dev/null
done
# the deployer needs: push images, deploy Cloud Run, act as the runtime account
for role in roles/run.admin roles/artifactregistry.writer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$DEPLOY_EMAIL" --role "$role" --condition None >/dev/null
done
gcloud iam service-accounts add-iam-policy-binding "$RUN_EMAIL" \
  --member "serviceAccount:$DEPLOY_EMAIL" --role roles/iam.serviceAccountUser >/dev/null
# Cloud Build runs as the project's default build identity. In projects created since 2024 that is the
# Compute Engine default account, which starts with too few rights to build and push the image.
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format 'value(projectNumber)')"
for build_sa in "${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" "${PROJECT_NUMBER}@cloudbuild.gserviceaccount.com"; do
  if gcloud iam service-accounts describe "$build_sa" >/dev/null 2>&1 || [[ "$build_sa" == *cloudbuild* ]]; then
    gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$build_sa" \
      --role roles/cloudbuild.builds.builder --condition None >/dev/null 2>&1 && echo "  build identity ready: $build_sa" || true
  fi
done
echo "done. next: ./02_cloudsql.sh"
