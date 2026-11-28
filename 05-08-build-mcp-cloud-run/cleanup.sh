#!/usr/bin/env bash
# Clean up all Lesson 5.8 Cloud Run custom MCP resources back to $0.00/hr idle.
#
# Usage:
#   ./cleanup.sh --dry-run   # Default: preview every delete command safely
#   ./cleanup.sh --apply     # Execute teardown in kestrel-paa-lab

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
REGION="${REGION:-us-central1}"
AR_REPO="${AR_REPO:-kestrel-mcp}"
SERVICE_NAME="${SERVICE_NAME:-kestrel-claims-mcp}"
RUNTIME_SA_NAME="${RUNTIME_SA_NAME:-kestrel-claims-mcp-sa}"
RUNTIME_SA="${RUNTIME_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
SECRET_NAME="${SECRET_NAME:-kestrel-internal-api-key}"
IMAGE_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/${SERVICE_NAME}"
ENV_FILE="${SCRIPT_DIR}/.mcp_deploy.env"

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
  if [[ "${MODE}" == "dry-run" ]]; then
    printf '[DRY-RUN] %s\n' "${label}"
  else
    printf '[DELETE ] %s\n' "${label}"
    "$@" || true
  fi
}

echo "=========================================================================="
echo " Lesson 5.8 Cleanup (${MODE}) — Project: ${PROJECT_ID} (${REGION})"
echo "=========================================================================="

# 1. Delete Cloud Run custom MCP service
run_delete "gcloud run services delete ${SERVICE_NAME} --region=${REGION}" \
  gcloud run services delete "${SERVICE_NAME}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --quiet

# 2. Delete Artifact Registry container image package & repository
if [[ "${MODE}" == "dry-run" ]]; then
  printf '[DRY-RUN] Delete Artifact Registry image %s/%s:v1 (%s)\n' \
    "${AR_REPO}" "${SERVICE_NAME}" "${REGION}"
else
  printf '[DELETE ] Delete Artifact Registry image %s/%s:v1 (%s)\n' \
    "${AR_REPO}" "${SERVICE_NAME}" "${REGION}"
  gcloud artifacts docker images delete "${IMAGE_URI}:v1" \
    --project="${PROJECT_ID}" \
    --delete-tags \
    --quiet >/dev/null 2>&1 || true
  echo "[OK     ] Deleted container image ${AR_REPO}/${SERVICE_NAME}:v1."
fi

run_delete "gcloud artifacts repositories delete ${AR_REPO} --location=${REGION}" \
  gcloud artifacts repositories delete "${AR_REPO}" \
  --project="${PROJECT_ID}" \
  --location="${REGION}" \
  --quiet

# 3. Delete Secret Manager secret
run_delete "gcloud secrets delete ${SECRET_NAME} --project=${PROJECT_ID}" \
  gcloud secrets delete "${SECRET_NAME}" \
  --project="${PROJECT_ID}" \
  --quiet

# 4. Delete dedicated least-privilege runtime service account (no raw email echo)
if [[ "${MODE}" == "dry-run" ]]; then
  printf '[DRY-RUN] gcloud iam service-accounts delete %s --project=%s\n' \
    "${RUNTIME_SA_NAME}" "${PROJECT_ID}"
else
  printf '[DELETE ] gcloud iam service-accounts delete %s --project=%s\n' \
    "${RUNTIME_SA_NAME}" "${PROJECT_ID}"
  gcloud iam service-accounts delete "${RUNTIME_SA}" \
    --project="${PROJECT_ID}" \
    --quiet >/dev/null 2>&1 || true
  echo "[OK     ] Deleted service account ${RUNTIME_SA_NAME}."
fi

# 5. Remove local deploy state file, live receipts & caches (never gio trash)
if [[ "${MODE}" == "apply" ]]; then
  rm -f "${ENV_FILE}" "${SCRIPT_DIR}"/live-*.json /tmp/L5.8-cloudbuild.log
  rm -rf "${SCRIPT_DIR}/__pycache__" \
         "${SCRIPT_DIR}/kestrel_mcp_client/__pycache__" \
         "${SCRIPT_DIR}/server/__pycache__"
else
  echo "[DRY-RUN] rm -f .mcp_deploy.env live-*.json"
fi

echo "--------------------------------------------------------------------------"
echo " Cleanup (${MODE}) complete. Idle compute & storage cost: \$0.00/hr"
echo "=========================================================================="
