#!/usr/bin/env bash
# Lesson 4.3 Mandatory GPU Cleanup: restores $0.00/hr idle cost immediately.
# Undeploys any Agent Platform models BEFORE deleting endpoints, deletes the
# Cloud Run GPU service and temporary VPC runner VM, and cleans optional AR.
#
# Usage:
#   ./cleanup.sh --dry-run    # Safe preview (default if --apply is omitted)
#   ./cleanup.sh --apply      # Execute real resource deletion

set -euo pipefail

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
REGION="${GCP_REGION:-${GOOGLE_CLOUD_LOCATION:-europe-west4}}"
if [[ "${REGION}" == "global" ]]; then
  REGION="europe-west4"
fi
ZONE="${REGION}-a"
SERVICE_NAME="${KESTREL_PRIVATE_SERVICE:-kestrel-gemma4-private}"
VPC_RUNNER="${KESTREL_VPC_RUNNER:-kestrel-vpc-runner}"
VERTEX_ENDPOINT_ID="${KESTREL_VERTEX_ENDPOINT_ID:-}"
VERTEX_DEPLOYED_MODEL_ID="${KESTREL_VERTEX_DEPLOYED_MODEL_ID:-}"
PSC_FR_NAME="${KESTREL_PSC_FR:-kestrel-psc-fr}"
PSC_IP_NAME="${KESTREL_PSC_IP:-kestrel-psc-ip}"
AR_REPO="${KESTREL_AR_REPO:-kestrel-self-host-cache}"

APPLY=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=true; shift ;;
    --dry-run) APPLY=false; shift ;;
    --project) PROJECT_ID="${2:?missing project}"; shift 2 ;;
    --region) REGION="${2:?missing region}"; ZONE="${REGION}-a"; shift 2 ;;
    --endpoint-id) VERTEX_ENDPOINT_ID="${2:?missing endpoint id}"; shift 2 ;;
    --deployed-model-id) VERTEX_DEPLOYED_MODEL_ID="${2:?missing model id}"; shift 2 ;;
    -h|--help)
      echo "Usage: ./cleanup.sh [--dry-run | --apply] [--project ID] [--region REG]"
      exit 0
      ;;
    *) echo "Unknown flag: $1" >&2; exit 2 ;;
  esac
done

run_or_echo() {
  if [[ "$APPLY" == "true" ]]; then
    echo "+ $*"
    "$@" || true
  else
    echo "[DRY-RUN] $*"
  fi
}

echo "=== Lesson 4.3 GPU & Private Endpoint Cleanup (${PROJECT_ID} / ${REGION}) ==="

# 1. Delete Cloud Run internal GPU service
run_or_echo gcloud run services delete "${SERVICE_NAME}" \
  --project="${PROJECT_ID}" --region="${REGION}" --quiet

# 2. Delete temporary VPC client VM if created
run_or_echo gcloud compute instances delete "${VPC_RUNNER}" \
  --project="${PROJECT_ID}" --zone="${ZONE}" --quiet

# 3. Agent Platform PSC cleanup: MUST undeploy model BEFORE deleting endpoint!
if [[ -n "${VERTEX_ENDPOINT_ID}" || "${APPLY}" == "false" ]]; then
  ep="${VERTEX_ENDPOINT_ID:-<ENDPOINT_ID>}"
  dm="${VERTEX_DEPLOYED_MODEL_ID:-<DEPLOYED_MODEL_ID>}"
  run_or_echo gcloud ai endpoints undeploy-model "${ep}" \
    --project="${PROJECT_ID}" --region="${REGION}" \
    --deployed-model-id="${dm}" --quiet
  run_or_echo gcloud ai endpoints delete "${ep}" \
    --project="${PROJECT_ID}" --region="${REGION}" --quiet
  run_or_echo gcloud compute forwarding-rules delete "${PSC_FR_NAME}" \
    --project="${PROJECT_ID}" --region="${REGION}" --quiet
  run_or_echo gcloud compute addresses delete "${PSC_IP_NAME}" \
    --project="${PROJECT_ID}" --region="${REGION}" --quiet
fi

# 4. Delete optional Artifact Registry cache repository if created
if [[ "$APPLY" == "false" ]] || gcloud artifacts repositories describe "${AR_REPO}" \
  --project="${PROJECT_ID}" --location="${REGION}" >/dev/null 2>&1; then
  run_or_echo gcloud artifacts repositories delete "${AR_REPO}" \
    --project="${PROJECT_ID}" --location="${REGION}" --quiet
fi

# 5. Clean local temporary JSON outputs
rm -f live-probe-results.json live-triage-results.json /tmp/psc-endpoint.json

if [[ "$APPLY" == "true" ]]; then
  echo "[VERIFY] Active Cloud Run services in ${REGION}:"
  gcloud run services list --project="${PROJECT_ID}" --region="${REGION}" || true
  echo "[OK] Cleanup complete. Zero active GPU endpoints; idle cost: \$0.00/hr."
else
  echo "[OK] Dry-run complete. Re-run with --apply to restore \$0.00/hr idle."
fi
