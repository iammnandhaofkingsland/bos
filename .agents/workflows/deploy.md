---
description: Build and deploy BOS to Google Cloud Run, then smoke-test it
---
1. Read `infra/gcp/env.sh`. If PROJECT_ID is still `your-gcp-project-id`, ask the user for their project id and stop.
2. Run `python bos.py test`. Stop and report if any test fails.
3. Show the user: project id, region, service name. Ask "Deploy now?" and wait for an explicit yes.
4. Do not run Google Cloud commands on the laptop. Tell the user to open Cloud Shell, `cd ~/bos && git pull`,
   then paste `bash infra/gcp/04_deploy.sh`. (Pushing to main also deploys through GitHub Actions.)
5. When it finishes, call `<URL>/readyz` and report the live URL `<URL>/app` and the health result.
6. If the Cloud Run MCP server is installed, use its get-service-log tool to show the last 20 log lines.
