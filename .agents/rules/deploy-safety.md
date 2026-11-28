---
trigger: model_decision
description: Apply when deploying, changing Google Cloud resources, IAM, secrets or the database
---
- Deploy only with `infra/gcp/04_deploy.sh` or the `/deploy` workflow, never by hand-built gcloud commands.
- Never run `infra/gcp/99_teardown.sh`, `gcloud sql instances delete` or `alembic downgrade` against Cloud SQL
  unless the user typed that exact request in this conversation.
- Before a deploy, show the user the project id, region and service name, and wait for a yes.
- After a deploy, call the service's `/readyz` and report the URL and the result.
- Grant the narrowest IAM role that works; never grant Owner or Editor to a service account.
