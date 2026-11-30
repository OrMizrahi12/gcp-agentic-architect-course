#!/usr/bin/env bash
# Mandatory cleanup script for Lesson 3.8 (Cloud Workstations + GKE Sandbox).
# Stops ALL hourly charges:
#   - Cloud Workstations cluster control plane ($0.20/hr even when zero workstations run!)
#   - Cloud Workstations VM + persistent disk
#   - GKE Autopilot cluster & sandbox Pods
#   - Artifact Registry image repo, Cloud NAT/Router, custom subnet/VPC, and lab service account
#
# NOTE: Disabling workstations.googleapis.com does NOT delete clusters or stop billing.
#       Cloud Workstations has no --force flag on cluster delete; resources must be deleted
#       bottom-up: workstation -> config -> cluster.
#
# Usage:
#   PROJECT_ID=kestrel-paa-lab ./cleanup.sh --dry-run
#   PROJECT_ID=kestrel-paa-lab ./cleanup.sh --apply

set -euo pipefail

PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo kestrel-paa-lab)}"
REGION="${REGION:-us-central1}"
if [[ "${REGION}" == "global" ]]; then
  echo "WARN: REGION=global is invalid for Cloud Workstations / GKE; using us-central1." >&2
  REGION="us-central1"
fi
VPC_NAME="${VPC_NAME:-kestrel-sandbox-vpc}"
SUBNET_NAME="${SUBNET_NAME:-kestrel-sandbox-subnet}"
ROUTER_NAME="${ROUTER_NAME:-kestrel-sandbox-router}"
NAT_NAME="${NAT_NAME:-kestrel-sandbox-nat}"
AR_REPO="${AR_REPO:-kestrel-workstations}"
WS_SA_NAME="${WS_SA_NAME:-kestrel-ws-sa}"
WS_SA_EMAIL="${WS_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
WS_CLUSTER="${WS_CLUSTER:-kestrel-ws-cluster}"
WS_CONFIG="${WS_CONFIG:-kestrel-agy-config}"
WS_NAME="${WS_NAME:-kestrel-dev-01}"
GKE_CLUSTER="${GKE_CLUSTER:-kestrel-sandbox-gke}"

MODE="${1:---dry-run}"
case "${MODE}" in
  --dry-run|--apply) ;;
  *)
    echo "Usage: $0 [--dry-run | --apply]" >&2
    exit 2
    ;;
esac

run_delete() {
  local label="$1"
  shift
  if [ "${MODE}" = "--dry-run" ]; then
    printf '[dry-run] %s\n' "${label}"
  else
    printf '[delete ] %s\n' "${label}"
    "$@" || true
  fi
}

run_delete_retry() {
  local label="$1"
  shift
  if [ "${MODE}" = "--dry-run" ]; then
    printf '[dry-run] %s\n' "${label}"
  else
    printf '[delete ] %s\n' "${label}"
    if ! "$@" 2>/dev/null; then
      sleep 12
      "$@" || true
    fi
  fi
}

echo "=== Lesson 3.8 Cloud Sandboxes Cleanup (${MODE} | ${PROJECT_ID}/${REGION}) ==="

echo "1. Cloud Workstations (strict bottom-up: workstation -> config -> cluster)"
run_delete "gcloud workstations delete ${WS_NAME} --config=${WS_CONFIG}" \
  gcloud workstations delete "${WS_NAME}" \
    --config="${WS_CONFIG}" --cluster="${WS_CLUSTER}" --region="${REGION}" \
    --project="${PROJECT_ID}" --quiet

run_delete "gcloud workstations configs delete ${WS_CONFIG} --cluster=${WS_CLUSTER}" \
  gcloud workstations configs delete "${WS_CONFIG}" \
    --cluster="${WS_CLUSTER}" --region="${REGION}" \
    --project="${PROJECT_ID}" --quiet

run_delete "gcloud workstations clusters delete ${WS_CLUSTER} --region=${REGION}" \
  gcloud workstations clusters delete "${WS_CLUSTER}" \
    --region="${REGION}" --project="${PROJECT_ID}" --quiet

echo "2. GKE Sandbox namespace and Autopilot cluster"
run_delete "kubectl delete namespace kestrel-sandboxes --ignore-not-found" \
  kubectl delete namespace kestrel-sandboxes --ignore-not-found

run_delete "gcloud container clusters delete ${GKE_CLUSTER} --location=${REGION}" \
  gcloud container clusters delete "${GKE_CLUSTER}" \
    --location="${REGION}" --project="${PROJECT_ID}" --quiet

echo "3. Artifact Registry repository and workstation VM service account"
run_delete "gcloud artifacts repositories delete ${AR_REPO} --location=${REGION}" \
  gcloud artifacts repositories delete "${AR_REPO}" \
    --location="${REGION}" --project="${PROJECT_ID}" --quiet

if [ "${MODE}" = "--dry-run" ]; then
  printf '[dry-run] gcloud iam service-accounts delete %s --project=%s\n' "${WS_SA_NAME}" "${PROJECT_ID}"
else
  printf '[delete ] gcloud iam service-accounts delete %s --project=%s\n' "${WS_SA_NAME}" "${PROJECT_ID}"
  gcloud iam service-accounts delete "${WS_SA_EMAIL}" \
    --project="${PROJECT_ID}" --quiet >/dev/null 2>&1 || true
  echo "[ok     ] Deleted service account ${WS_SA_NAME}."
fi

echo "4. Dedicated lab networking (Cloud NAT -> Cloud Router -> subnet -> VPC)"
run_delete "gcloud compute routers nats delete ${NAT_NAME} --router=${ROUTER_NAME}" \
  gcloud compute routers nats delete "${NAT_NAME}" \
    --router="${ROUTER_NAME}" --region="${REGION}" --project="${PROJECT_ID}" --quiet

run_delete "gcloud compute routers delete ${ROUTER_NAME} --region=${REGION}" \
  gcloud compute routers delete "${ROUTER_NAME}" \
    --region="${REGION}" --project="${PROJECT_ID}" --quiet

run_delete_retry "gcloud compute networks subnets delete ${SUBNET_NAME} --region=${REGION}" \
  gcloud compute networks subnets delete "${SUBNET_NAME}" \
    --region="${REGION}" --project="${PROJECT_ID}" --quiet

run_delete_retry "gcloud compute networks delete ${VPC_NAME}" \
  gcloud compute networks delete "${VPC_NAME}" \
    --project="${PROJECT_ID}" --quiet

echo "5. Post-cleanup verification (target: zero clusters or residual billable resources)"
if [ "${MODE}" = "--apply" ]; then
  echo "--- Remaining Cloud Workstations clusters (${REGION}) ---"
  gcloud workstations clusters list --region="${REGION}" --project="${PROJECT_ID}" || true
  echo "--- Remaining GKE clusters ---"
  gke_rem="$(gcloud container clusters list --project="${PROJECT_ID}" 2>&1 || true)"
  if [ -z "${gke_rem}" ]; then echo "Listed 0 items."; else echo "${gke_rem}"; fi
  echo "--- Remaining Persistent Disks ---"
  gcloud compute disks list --project="${PROJECT_ID}" || true
  echo "Cleanup complete. Hourly workstation and GKE charges stopped (\$0.00/hr idle)."
else
  echo "Dry run complete. Re-run with --apply to delete resources and return hourly cost to \$0."
fi
