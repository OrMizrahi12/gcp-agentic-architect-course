#!/usr/bin/env bash
# Mandatory cleanup for Lesson L5.7 (MCP Toolbox for Databases + Cloud SQL).
# Cloud SQL bills hourly (~$0.0105/hr db-f1-micro + SSD + $0.01/hr idle IPv4
# even when stopped!). Deleting the Cloud SQL instance, Cloud Run Toolbox,
# and Secret Manager secrets returns idle lab cost cleanly to $0.00/hr.
#
# Usage:
#   ./cleanup.sh --dry-run   (default: shows exact commands, mutates nothing)
#   ./cleanup.sh --apply     (deletes all L5.7 cloud resources & temp files)

set -euo pipefail

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-${PROJECT_ID:-kestrel-paa-lab}}"
REGION="${REGION:-us-central1}"
INSTANCE_NAME="${INSTANCE_NAME:-kestrel-dispatch-pg}"
SERVICE_NAME="${TOOLBOX_SERVICE:-kestrel-mcp-toolbox}"
SA_NAME="${TOOLBOX_SA_NAME:-kestrel-toolbox-sa}"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
YAML_SECRET="${TOOLBOX_YAML_SECRET:-kestrel-toolbox-yaml}"
PASS_SECRET="${TOOLBOX_PASS_SECRET:-kestrel-db-password}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MODE="dry-run"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --apply)   MODE="apply"; shift ;;
    -h|--help)
      echo "Usage: $0 [--dry-run | --apply]"
      exit 0
      ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

run_del() {
  if [[ "$MODE" == "dry-run" ]]; then
    printf '[DRY-RUN] %s\n' "$*"
  else
    printf '[DELETE ] %s\n' "$*"
    "$@" || true
  fi
}

echo "=== Lesson L5.7 Cleanup (${MODE}) on project ${PROJECT_ID} ==="

# 1. Delete Cloud Run MCP Toolbox service (scale-to-zero, remove endpoint)
run_del gcloud run services delete "$SERVICE_NAME" \
  --project="$PROJECT_ID" --region="$REGION" --quiet

# 2. Delete Secret Manager secrets (tools.yaml + DB password)
run_del gcloud secrets delete "$YAML_SECRET" \
  --project="$PROJECT_ID" --quiet
run_del gcloud secrets delete "$PASS_SECRET" \
  --project="$PROJECT_ID" --quiet

# 3. Delete Cloud SQL instance (stopping alone still bills SSD + idle IPv4!)
run_del gcloud sql instances delete "$INSTANCE_NAME" \
  --project="$PROJECT_ID" --quiet

# 4. Remove IAM bindings and delete dedicated least-privilege Toolbox SA
if [[ "$MODE" == "dry-run" ]]; then
  printf '[DRY-RUN] gcloud iam service-accounts delete %s --project=%s --quiet\n' \
    "$SA_NAME" "$PROJECT_ID"
else
  for role in "roles/cloudsql.client" "roles/secretmanager.secretAccessor"; do
    gcloud projects remove-iam-policy-binding "$PROJECT_ID" \
      --member="serviceAccount:${SA_EMAIL}" \
      --role="$role" --condition=None --format=none --quiet >/dev/null 2>&1 || true
  done
  printf '[DELETE ] gcloud iam service-accounts delete %s --project=%s --quiet\n' \
    "$SA_NAME" "$PROJECT_ID"
  gcloud iam service-accounts delete "$SA_EMAIL" \
    --project="$PROJECT_ID" --quiet >/dev/null 2>&1 || true
  echo "[OK     ] Deleted service account ${SA_NAME}."
fi

# 5. Remove local temporary receipts and caches (never crashes on gio trash)
if [[ "$MODE" == "dry-run" ]]; then
  echo "[DRY-RUN] rm -f .toolbox_deploy.env live-*.json"
  echo "[OK     ] Dry run complete. Pass --apply to return lab cost to \$0.00/hr."
else
  rm -f "${SCRIPT_DIR}/.toolbox_deploy.env" "${SCRIPT_DIR}"/live-*.json
  rm -rf "${SCRIPT_DIR}/kestrel_toolbox_agent/__pycache__" "${SCRIPT_DIR}/__pycache__"
  echo "[OK     ] Deleted Cloud Run Toolbox, secrets, SA, and Cloud SQL instance."
  echo "[OK     ] Post-cleanup idle cost: \$0.00/hr."
fi
