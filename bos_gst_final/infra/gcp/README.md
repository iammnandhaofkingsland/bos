# Deploying BOS to Google Cloud

Region `asia-south1` (Mumbai). Cloud Run runs the API and web console; Cloud SQL holds the books; Secret Manager
holds every secret; Cloud Build builds the image. Optional: Memorystore for Redis when you scale past one instance.

```bash
# In Cloud Shell (already signed in). Your values live in env.local.sh, which git ignores:
printf 'export PROJECT_ID=%s\nexport GITHUB_REPO=%s\n' my-project-123 my-user/bos > infra/gcp/env.local.sh
source infra/gcp/env.sh
bash infra/gcp/01_bootstrap.sh      # APIs, registry, two service accounts
bash infra/gcp/02_cloudsql.sh       # Postgres 16 + DATABASE_URL secret (5-10 min)
bash infra/gcp/03_secrets.sh        # JWT secret, optional Claude / Sarvam keys
bash infra/gcp/04_deploy.sh         # build + deploy; prints the live URL
bash infra/gcp/05_github_wif.sh     # keyless deploys from GitHub Actions (prints the 4 variables to add)
```

After the hackathon: `bash infra/gcp/99_teardown.sh` removes everything so nothing keeps billing.


## GST filing (added 26 Nov 2026)
- `03_secrets.sh` now also creates `CRON_KEY` (random) and asks for `GSP_API_KEY` / `GSP_API_SECRET`. Press
  Enter to skip the GSP keys: GST filing then stays in **practice mode** (nothing reaches the GST portal).
- `04_deploy.sh` switches to real filing only when the GSP secrets exist **and** you run it as
  `GSP_BASE_URL=https://<your-gsp-host> ./04_deploy.sh`. Otherwise it sets `GST_PROVIDER=sandbox`.
- `07_gst_scheduler.sh` (new) creates a Cloud Scheduler job that calls `POST /v1/gst/cron` with the
  `X-Cron-Key` header at 07:00 IST on the 1st, 5th and 9th of each month. It only **prepares** returns; filing
  always waits for the owner's approval and the OTP from the GST portal.
