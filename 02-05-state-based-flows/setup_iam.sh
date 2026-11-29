#!/usr/bin/env bash
# Enable Dialogflow API and grant CX Agent Studio service agent access (Lesson 2.5)
set -euo pipefail

MODE="--dry-run"
if [[ "${1:-}" == "--apply" ]]; then
  MODE="--apply"
elif [[ "${1:-}" != "" && "${1:-}" != "--dry-run" ]]; then
  echo "Usage: $0 [--dry-run | --apply]" >&2
  exit 2
fi

PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || true)}"
if [[ -z "$PROJECT_ID" ]]; then
  echo "Set PROJECT_ID or run 'gcloud config set project <PROJECT_ID>' first." >&2
  exit 1
fi

PROJECT_NUMBER="${PROJECT_NUMBER:-$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)' 2>/dev/null || echo '<PROJECT_NUMBER>')}"
MEMBER="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-ces.iam.gserviceaccount.com"

echo "Lesson 2.5 Dialogflow API & IAM Setup ($MODE)"
echo "  Project : ${PROJECT_ID}"
echo "  Role    : roles/dialogflow.client"
echo "  Member  : serviceAccount:service-<PROJECT_NUMBER>@gcp-sa-ces.iam.gserviceaccount.com"

if [[ "$MODE" == "--dry-run" ]]; then
  echo "[DRY-RUN] Would run:"
  echo "  gcloud services enable dialogflow.googleapis.com --project=\"$PROJECT_ID\""
  echo "  gcloud projects add-iam-policy-binding \"$PROJECT_ID\" --member=\"$MEMBER\" --role=\"roles/dialogflow.client\""
  exit 0
fi

gcloud services enable dialogflow.googleapis.com --project="$PROJECT_ID"
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="$MEMBER" \
  --role="roles/dialogflow.client" >/dev/null
echo "[OK] Enabled dialogflow.googleapis.com and granted roles/dialogflow.client."
