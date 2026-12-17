#!/usr/bin/env bash
# Usage: scripts/deploy_frontend.sh <ApiUrl from sam deploy> [existing-amplify-app-id]
set -euo pipefail
API_URL="${1:?usage: deploy_frontend.sh <ApiUrl> [app-id]}"
REGION="${AWS_REGION:-ap-south-1}"
cd "$(dirname "$0")/../web"
echo "window.KK_API = \"${API_URL%/}\";" > config.js
APP_ID="${2:-$(aws amplify create-app --name kahaani-kaal --region "$REGION" --query app.appId --output text)}"
aws amplify create-branch --app-id "$APP_ID" --branch-name main --region "$REGION" >/dev/null 2>&1 || true
rm -f /tmp/kk-web.zip && zip -qr /tmp/kk-web.zip . -x '*.DS_Store'
read -r JOB URL < <(aws amplify create-deployment --app-id "$APP_ID" --branch-name main --region "$REGION" \
  --query '[jobId,zipUploadUrl]' --output text)
curl -sS -T /tmp/kk-web.zip "$URL"
aws amplify start-deployment --app-id "$APP_ID" --branch-name main --job-id "$JOB" --region "$REGION" >/dev/null
echo "Deploying. Live in ~1 min at: https://main.${APP_ID}.amplifyapp.com   (app id: ${APP_ID})"
