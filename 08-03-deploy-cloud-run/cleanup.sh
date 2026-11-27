#!/usr/bin/env bash
# Clean up ALL Lesson 8.3 Cloud Run & optional Cloud SQL resources back to
# $0.00/hr idle. Stopping a Cloud SQL instance still bills $0.01/hr for an
# idle public IPv4 address, so this script DELETES the instance completely.
#
# Usage:
#   ./cleanup.sh --dry-run   # Default: preview every delete safely
#   ./cleanup.sh --apply     # Execute full teardown in kestrel-paa-lab

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
REGION="${REGION:-us-central1}"
if [[ "${REGION}" == "global" ]]; then REGION="us-central1"; fi
SERVICE_NAME="${SERVICE_NAME:-kestrel-dispatch-run}"
AR_REPO="${AR_REPO:-kestrel-agents}"
CLOUDSQL_NAME="${CLOUDSQL_NAME:-kestrel-sessions-pg}"
SECRET_NAME="${SECRET_NAME:-kestrel-db-url}"
RUNTIME_SA_NAME="${RUNTIME_SA_NAME:-kestrel-dispatch-run-sa}"
RUNTIME_SA="${RUNTIME_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
MODE="dry-run"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --apply)   MODE="apply"; shift ;;
    -h|--help)
      echo "Usage: ./cleanup.sh [--dry-run | --apply]"
      exit 0
      ;;
    *) echo "Unknown flag: $1" >&2; exit 2 ;;
  esac
done

run_delete() {
  local label="$1"
  shift
  if [[ "${MODE}" == "apply" ]]; then
    local err
    if err="$("$@" 2>&1 >/dev/null)"; then
      echo "[DELETED] ${label}"
    elif echo "${err}" | grep -qiE \
      "not found|not_found|does not exist|disabled|404"; then
      echo "[CLEAN]   ${label} (not present)"
    else
      echo "[WARN]    ${label}: ${err}"
    fi
  else
    echo "+ $*"
  fi
}

echo "===================================================================="
echo " Lesson 8.3 Cleanup (${MODE}) -- Project: ${PROJECT_ID} (${REGION})"
echo "===================================================================="

# 1. Delete Cloud Run service
run_delete "Cloud Run service (${SERVICE_NAME})" \
  gcloud run services delete "${SERVICE_NAME}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --quiet

# 2. Delete Artifact Registry repo/images (including Cloud Run source repo)
run_delete "Artifact Registry (${AR_REPO})" \
  gcloud artifacts repositories delete "${AR_REPO}" \
  --project="${PROJECT_ID}" \
  --location="${REGION}" \
  --quiet

run_delete "Artifact Registry (cloud-run-source-deploy)" \
  gcloud artifacts repositories delete "cloud-run-source-deploy" \
  --project="${PROJECT_ID}" \
  --location="${REGION}" \
  --quiet

# 3. Delete Cloud SQL instance (stopping leaves $0.01/hr idle public IPv4!)
run_delete "Cloud SQL instance (${CLOUDSQL_NAME})" \
  gcloud sql instances delete "${CLOUDSQL_NAME}" \
  --project="${PROJECT_ID}" \
  --quiet

# 4. Delete optional Secret Manager DB URI & dedicated runtime SA
run_delete "Secret Manager (${SECRET_NAME})" \
  gcloud secrets delete "${SECRET_NAME}" \
  --project="${PROJECT_ID}" \
  --quiet

run_delete "Runtime Service Account (${RUNTIME_SA_NAME})" \
  gcloud iam service-accounts delete "${RUNTIME_SA}" \
  --project="${PROJECT_ID}" \
  --quiet

# 5. Remove local demo SQLite DB & deploy env file
for f in "${SCRIPT_DIR}/.sessions_demo.db" \
         "${SCRIPT_DIR}/.cloud_run_deploy.env"; do
  if [[ "${MODE}" == "apply" ]]; then
    rm -f "${f}"
    echo "[REMOVED] local $(basename "${f}")"
  else
    echo "+ rm -f ${f}"
  fi
done

echo "--------------------------------------------------------------------"
echo " Cleanup (${MODE}) complete. Idle cloud cost: \$0.00/hr"
echo "===================================================================="
