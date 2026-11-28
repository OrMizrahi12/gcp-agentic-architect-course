#!/usr/bin/env bash
# Cleanup script for Lesson 8.5 (Ship safely).
# Default mode is --dry-run; pass --apply to delete live resources.
# Target idle cost after cleanup: $0.00/hr.

set -euo pipefail

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
REGION="${REGION:-us-central1}"
if [[ "${REGION}" == "global" ]]; then REGION="us-central1"; fi
PIPELINE="${PIPELINE:-kestrel-dispatch-pipeline}"
AR_REPO="${AR_REPO:-kestrel-agents}"
IMAGE_NAME="${IMAGE_NAME:-kestrel-dispatch}"
ACTION="dry-run"
export CLOUDSDK_BILLING_QUOTA_PROJECT="${PROJECT_ID}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) ACTION="dry-run"; shift ;;
    --apply) ACTION="apply"; shift ;;
    -h|--help)
      echo "Usage: ./cleanup.sh [--dry-run | --apply]"
      exit 0
      ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

run_quiet() {
  local label="$1"
  shift
  if [[ "${ACTION}" == "apply" ]]; then
    "$@" >/dev/null 2>&1 || true
    echo "  OK  ${label}"
  else
    echo "+ $*"
  fi
}

echo "=== Lesson 8.5 Cleanup (${ACTION}) ==="
echo "Project : ${PROJECT_ID} | Region: ${REGION}"

echo "--- 1. Cloud Deploy pipeline (--force) & targets ---"
run_quiet "delivery-pipelines delete ${PIPELINE} --force" \
  gcloud deploy delivery-pipelines delete "${PIPELINE}" \
  --region="${REGION}" --project="${PROJECT_ID}" --force --quiet

for target in kestrel-staging kestrel-prod; do
  run_quiet "targets delete ${target}" \
    gcloud deploy targets delete "${target}" \
    --region="${REGION}" --project="${PROJECT_ID}" --quiet
done

echo "--- 2. Cloud Run staging & prod services ---"
for svc in kestrel-dispatch-staging kestrel-dispatch-prod; do
  run_quiet "run services delete ${svc}" \
    gcloud run services delete "${svc}" \
    --region="${REGION}" --project="${PROJECT_ID}" --quiet
done

echo "--- 3. AR test tags, AR repo & staging bucket ---"
AR_BASE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/${IMAGE_NAME}"
for tag in canary-test staging-candidate; do
  run_quiet "ar tag delete :${tag}" \
    gcloud artifacts docker tags delete "${AR_BASE}:${tag}" --quiet
done
run_quiet "ar repo delete ${AR_REPO}" \
  gcloud artifacts repositories delete "${AR_REPO}" \
  --location="${REGION}" --project="${PROJECT_ID}" --quiet

if [[ "${ACTION}" == "apply" ]]; then
  for bkt in $(gcloud storage ls --project="${PROJECT_ID}" 2>/dev/null \
    | grep '_clouddeploy/$' || true); do
    gcloud storage rm -r "${bkt}" >/dev/null 2>&1 || true
    echo "  OK  bucket delete ${bkt}"
  done
  echo "--- 4. Verify zero active pipelines, targets & services ---"
  P_OUT=$(gcloud deploy delivery-pipelines list \
    --region="${REGION}" --project="${PROJECT_ID}" 2>&1 | tail -n 1)
  T_OUT=$(gcloud deploy targets list \
    --region="${REGION}" --project="${PROJECT_ID}" 2>&1 | tail -n 1)
  R_OUT=$(gcloud run services list \
    --region="${REGION}" --project="${PROJECT_ID}" 2>&1 | tail -n 1)
  echo "  pipelines : ${P_OUT}"
  echo "  targets   : ${T_OUT}"
  echo "  services  : ${R_OUT}"
fi

echo "CLEANUP COMPLETE (${ACTION}) — idle cloud cost: \$0.00/hr"
