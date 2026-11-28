#!/usr/bin/env bash
# Lets GitHub Actions deploy without any stored key: Workload Identity Federation, limited to one repository.
set -euo pipefail
source "$(dirname "$0")/env.sh"
POOL=github
PROVIDER=github-oidc
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format 'value(projectNumber)')"
DEPLOY_EMAIL="$DEPLOY_SA@$PROJECT_ID.iam.gserviceaccount.com"

gcloud iam workload-identity-pools describe "$POOL" --location global >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools create "$POOL" --location global --display-name "GitHub Actions"

gcloud iam workload-identity-pools providers describe "$PROVIDER" --location global --workload-identity-pool "$POOL" >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location global --workload-identity-pool "$POOL" \
    --issuer-uri "https://token.actions.githubusercontent.com" \
    --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
    --attribute-condition "assertion.repository == '${GITHUB_REPO}'"

gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_EMAIL" --role roles/iam.workloadIdentityUser \
  --member "principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}/attribute.repository/${GITHUB_REPO}" >/dev/null
# Cloud Build is used by the deploy workflow to build the image
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$DEPLOY_EMAIL" --role roles/cloudbuild.builds.editor --condition None >/dev/null
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$DEPLOY_EMAIL" --role roles/serviceusage.serviceUsageConsumer --condition None >/dev/null
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$DEPLOY_EMAIL" --role roles/storage.admin --condition None >/dev/null
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$DEPLOY_EMAIL" --role roles/secretmanager.viewer --condition None >/dev/null
# the deployer starts builds that run as the project's build identity, so it may act as that identity
for build_sa in "${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" "${PROJECT_NUMBER}@cloudbuild.gserviceaccount.com"; do
  gcloud iam service-accounts add-iam-policy-binding "$build_sa" --member "serviceAccount:$DEPLOY_EMAIL" \
    --role roles/iam.serviceAccountUser >/dev/null 2>&1 || true
done

cat <<OUT

Add these as GitHub repository variables (Settings → Secrets and variables → Actions → Variables):
  GCP_PROJECT_ID      = $PROJECT_ID
  GCP_REGION          = $REGION
  GCP_WIF_PROVIDER    = projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}/providers/${PROVIDER}
  GCP_DEPLOY_SA       = $DEPLOY_EMAIL
No secrets are needed in GitHub.
OUT
