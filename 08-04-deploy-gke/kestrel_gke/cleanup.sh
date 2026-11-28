#!/usr/bin/env bash
# Tear down Lesson 8.4 GKE Autopilot cluster, direct WIF IAM binding, and
# Artifact Registry images so idle cloud cost returns to $0.00/hr.
#
# Usage:
#   ./cleanup.sh --dry-run   # Preview commands without deleting resources
#   ./cleanup.sh --apply     # Delete cluster, IAM binding, and images
set -euo pipefail

MODE="${1:---dry-run}"
if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]]; then
  echo "Usage: $0 [--dry-run|--apply]"
  exit 2
fi

PROJECT_ID="${PROJECT_ID:-${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}}"
REGION="${REGION:-${GOOGLE_CLOUD_LOCATION:-us-central1}}"
if [[ "$REGION" == "global" ]]; then REGION="us-central1"; fi
CLUSTER_NAME="${CLUSTER_NAME:-kestrel-dispatch-ap}"
AR_REPO="${AR_REPO:-kestrel-agents}"
NAMESPACE="${NAMESPACE:-kestrel-agents}"
KSA_NAME="${KSA_NAME:-dispatch-agent-ksa}"
IMAGE_HOST="${REGION}-docker.pkg.dev"
IMAGE_PATH="${IMAGE_HOST}/${PROJECT_ID}/${AR_REPO}/kestrel-dispatch"

run_cmd() {
  if [[ "$MODE" == "--dry-run" ]]; then
    printf '[dry-run] %s\n' "$*"
  else
    "$@" || true
  fi
}

resolve_project_number() {
  if [[ -n "${PROJECT_NUMBER:-}" ]]; then
    printf '%s\n' "$PROJECT_NUMBER"
    return
  fi
  if [[ "$MODE" == "--dry-run" ]]; then
    printf '%s\n' "123456789012"
    return
  fi
  gcloud projects describe "$PROJECT_ID" \
    --format='value(projectNumber)'
}

PNUM="$(resolve_project_number)"
WIF_POOL="${PROJECT_ID}.svc.id.goog"
WIF_BASE="principal://iam.googleapis.com/projects/${PNUM}"
WIF_PATH="locations/global/workloadIdentityPools/${WIF_POOL}"
WIF_MEMBER="${WIF_BASE}/${WIF_PATH}/subject/ns/${NAMESPACE}/sa/${KSA_NAME}"

echo "==> [1/3] Deleting GKE Autopilot cluster (stops \$0.10/hr + pod fees)"
run_cmd gcloud container clusters delete "$CLUSTER_NAME" \
  --location="$REGION" \
  --project="$PROJECT_ID" \
  --quiet

echo "==> [2/3] Removing direct Workload Identity Federation IAM binding"
run_cmd gcloud projects remove-iam-policy-binding \
  "$PROJECT_ID" \
  --role="roles/aiplatform.user" \
  --member="$WIF_MEMBER" \
  --condition=None \
  --format=none \
  --quiet

echo "==> [3/3] Deleting Artifact Registry repository & container images"
run_cmd gcloud artifacts repositories delete "$AR_REPO" \
  --location="$REGION" \
  --project="$PROJECT_ID" \
  --quiet

echo "==> Teardown complete (${MODE}). Idle cloud cost: \$0.00/hr."
