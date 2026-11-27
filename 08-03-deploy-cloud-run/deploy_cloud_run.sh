#!/usr/bin/env bash
# Deploy Kestrel Dispatch privately to Cloud Run (Lesson 8.3).
#
# Supports BOTH deployment paths:
#   --mode adk     : adk deploy cloud_run (auto Dockerfile + gcloud flags)
#   --mode gcloud  : custom Dockerfile + gcloud run deploy --source .
#
# Usage:
#   ./deploy_cloud_run.sh --mode adk --dry-run
#   ./deploy_cloud_run.sh --mode gcloud --ingress-mode internal --dry-run
#   ./deploy_cloud_run.sh --mode gcloud --step all --apply

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
REGION="${REGION:-us-central1}"
if [[ "${REGION}" == "global" ]]; then REGION="us-central1"; fi
SERVICE_NAME="${SERVICE_NAME:-kestrel-dispatch-run}"
AR_REPO="${AR_REPO:-kestrel-agents}"
RUNTIME_SA_NAME="${RUNTIME_SA_NAME:-kestrel-dispatch-run-sa}"
RUNTIME_SA="${RUNTIME_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
VPC_NETWORK="${VPC_NETWORK:-default}"
VPC_SUBNET="${VPC_SUBNET:-default}"
CLOUDSQL_INSTANCE="${CLOUDSQL_INSTANCE:-}"
SESSION_URI="${SESSION_SERVICE_URI:-}"
MIN_INSTANCES="${MIN_INSTANCES:-0}"
CONCURRENCY="${CONCURRENCY:-40}"
TIMEOUT_SEC="${TIMEOUT_SEC:-300}"
INGRESS_MODE="all-iam"
DEPLOY_MODE="adk"
STEP="deploy"
ACTION="dry-run"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) DEPLOY_MODE="$2"; shift 2 ;;
    --step) STEP="$2"; shift 2 ;;
    --ingress-mode) INGRESS_MODE="$2"; shift 2 ;;
    --session-uri) SESSION_URI="$2"; shift 2 ;;
    --cloudsql-instance) CLOUDSQL_INSTANCE="$2"; shift 2 ;;
    --min-instances) MIN_INSTANCES="$2"; shift 2 ;;
    --concurrency) CONCURRENCY="$2"; shift 2 ;;
    --timeout) TIMEOUT_SEC="$2"; shift 2 ;;
    --dry-run) ACTION="dry-run"; shift ;;
    --apply) ACTION="apply"; shift ;;
    -h|--help)
      echo "Usage: ./deploy_cloud_run.sh [--mode adk|gcloud]" \
        "[--step iam|deploy|verify-auth|all]" \
        "[--ingress-mode all-iam|internal|internal-alb]" \
        "[--dry-run|--apply]"
      exit 0
      ;;
    *) echo "Unknown flag: $1" >&2; exit 2 ;;
  esac
done

case "${INGRESS_MODE}" in
  all-iam) INGRESS_FLAG="all" ;;
  internal) INGRESS_FLAG="internal" ;;
  internal-alb) INGRESS_FLAG="internal-and-cloud-load-balancing" ;;
  *) echo "Invalid --ingress-mode: ${INGRESS_MODE}" >&2; exit 2 ;;
esac

if [[ -z "${SESSION_URI}" ]]; then
  SESSION_URI="agentengine://projects/${PROJECT_ID}/locations/${REGION}"
  SESSION_URI+="/reasoningEngines/REPLACE_ENGINE_ID"
fi

run_cmd() {
  echo "+ $*"
  if [[ "${ACTION}" == "apply" ]]; then
    "$@"
  fi
}

step_iam() {
  echo "--- Step 1: Dedicated least-privilege runtime Service Account ---"
  if [[ "${ACTION}" == "apply" ]]; then
    if gcloud iam service-accounts describe "${RUNTIME_SA}" \
        --project="${PROJECT_ID}" >/dev/null 2>&1; then
      echo "[OK] Runtime SA ready: ${RUNTIME_SA_NAME}"
    else
      gcloud iam service-accounts create "${RUNTIME_SA_NAME}" \
        --project="${PROJECT_ID}" \
        --display-name="Kestrel Dispatch Cloud Run Runtime" \
        >/dev/null 2>&1
      echo "[OK] Created runtime SA: ${RUNTIME_SA_NAME}"
      sleep 5
    fi
    for role in \
      roles/aiplatform.user \
      roles/cloudsql.client \
      roles/secretmanager.secretAccessor; do
      gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
        --member="serviceAccount:${RUNTIME_SA}" \
        --role="${role}" \
        --condition=None \
        --format=none \
        --quiet >/dev/null
      echo "[OK] Bound ${role}"
    done
    return
  fi

  run_cmd gcloud iam service-accounts create "${RUNTIME_SA_NAME}" \
    --project="${PROJECT_ID}" \
    --display-name="Kestrel Dispatch Cloud Run Runtime"

  for role in \
    roles/aiplatform.user \
    roles/cloudsql.client \
    roles/secretmanager.secretAccessor; do
    run_cmd gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
      --member="serviceAccount:${RUNTIME_SA}" \
      --role="${role}" \
      --condition=None \
      --format=none \
      --quiet
  done
}

step_deploy_adk() {
  echo "--- Step 2A: adk deploy cloud_run (private + persistent) ---"
  local extra_flags=(
    "--no-allow-unauthenticated"
    "--service-account=${RUNTIME_SA}"
    "--ingress=${INGRESS_FLAG}"
    "--min-instances=${MIN_INSTANCES}"
    "--concurrency=${CONCURRENCY}"
    "--timeout=${TIMEOUT_SEC}"
    "--cpu-throttling"
    "--network=${VPC_NETWORK}"
    "--subnet=${VPC_SUBNET}"
    "--vpc-egress=private-ranges-only"
    "--update-env-vars=GOOGLE_CLOUD_LOCATION=global"
  )
  if [[ -n "${CLOUDSQL_INSTANCE}" ]]; then
    extra_flags+=("--add-cloudsql-instances=${CLOUDSQL_INSTANCE}")
  fi

  run_cmd adk deploy cloud_run \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --service_name="${SERVICE_NAME}" \
    --app_name="kestrel_dispatch" \
    --session_service_uri="${SESSION_URI}" \
    --trace_to_cloud \
    "${SCRIPT_DIR}/kestrel_dispatch" \
    -- "${extra_flags[@]}"
}

step_deploy_gcloud() {
  echo "--- Step 2B: Dockerfile + gcloud run deploy --source . ---"
  local env_vars="GOOGLE_GENAI_USE_VERTEXAI=TRUE"
  env_vars+=",GOOGLE_CLOUD_PROJECT=${PROJECT_ID}"
  env_vars+=",GOOGLE_CLOUD_LOCATION=global"
  env_vars+=",REQUIRE_PERSISTENT_SESSIONS=1"
  env_vars+=",SESSION_SERVICE_URI=${SESSION_URI}"

  local deploy_flags=(
    "--source=${SCRIPT_DIR}"
    "--project=${PROJECT_ID}"
    "--region=${REGION}"
    "--no-allow-unauthenticated"
    "--service-account=${RUNTIME_SA}"
    "--ingress=${INGRESS_FLAG}"
    "--min-instances=${MIN_INSTANCES}"
    "--concurrency=${CONCURRENCY}"
    "--timeout=${TIMEOUT_SEC}"
    "--cpu-throttling"
    "--network=${VPC_NETWORK}"
    "--subnet=${VPC_SUBNET}"
    "--vpc-egress=private-ranges-only"
    "--set-env-vars=${env_vars}"
    "--quiet"
  )
  if [[ -n "${CLOUDSQL_INSTANCE}" ]]; then
    deploy_flags+=("--add-cloudsql-instances=${CLOUDSQL_INSTANCE}")
  fi

  if [[ "${ACTION}" == "apply" ]]; then
    echo "Flags: --no-allow-unauthenticated --ingress=${INGRESS_FLAG}"
    echo "  --service-account=${RUNTIME_SA_NAME} --min=${MIN_INSTANCES}"
    echo "  --concurrency=${CONCURRENCY} --timeout=${TIMEOUT_SEC}"
    echo "  --network=${VPC_NETWORK} --vpc-egress=private-ranges-only"
    echo "  --set-env-vars GOOGLE_CLOUD_LOCATION=global"
    gcloud run deploy "${SERVICE_NAME}" "${deploy_flags[@]}"
  else
    run_cmd gcloud run deploy "${SERVICE_NAME}" "${deploy_flags[@]}"
  fi
}

step_verify_auth() {
  echo "--- Step 3: Grant roles/run.invoker & verify 403 vs 200 ---"
  local caller_acct="${CALLER_ACCOUNT:-}"
  if [[ -z "${caller_acct}" ]]; then
    caller_acct="$(gcloud config get-value account 2>/dev/null \
      || echo 'admin@superpositionacademy.com')"
  fi

  if [[ "${ACTION}" == "apply" ]]; then
    gcloud run services add-iam-policy-binding "${SERVICE_NAME}" \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --member="user:${caller_acct}" \
      --role="roles/run.invoker" \
      --format=none \
      --quiet >/dev/null
    echo "[OK] Granted roles/run.invoker to active lab principal"
    local url
    url="$(gcloud run services describe "${SERVICE_NAME}" \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --format='value(status.url)')"
    echo "SERVICE_URL=${url}" > "${SCRIPT_DIR}/.cloud_run_deploy.env"
    echo "Unauthenticated check (expect 403):"
    curl -s -o /dev/null -w "HTTP %{http_code}\n" "${url}/status"
    echo "Authenticated OIDC check (expect 200):"
    local token code body
    token="$(gcloud auth print-identity-token)"
    for _ in 1 2 3 4 5 6; do
      body="$(curl -s -w '\n%{http_code}' \
        -H "Authorization: Bearer ${token}" "${url}/status")"
      code="${body##*$'\n'}"
      if [[ "${code}" == "200" ]]; then
        break
      fi
      sleep 3
    done
    echo "${body%$'\n'*}"
    echo "HTTP ${code}"
  else
    run_cmd gcloud run services add-iam-policy-binding "${SERVICE_NAME}" \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --member="user:${caller_acct}" \
      --role="roles/run.invoker" \
      --format=none \
      --quiet
    echo "+ curl -s -o /dev/null -w 'HTTP %{http_code}' <URL>/status"
    echo "+ curl -H 'Authorization: Bearer <OIDC_TOKEN>' <URL>/status"
  fi
}

echo "===================================================================="
echo " Kestrel Dispatch Cloud Run Deploy (${DEPLOY_MODE} | ${ACTION})"
echo " Project: ${PROJECT_ID} | ${REGION} | Ingress: ${INGRESS_FLAG}"
echo "===================================================================="

case "${STEP}" in
  iam) step_iam ;;
  deploy)
    if [[ "${DEPLOY_MODE}" == "adk" ]]; then
      step_deploy_adk
    elif [[ "${DEPLOY_MODE}" == "gcloud" ]]; then
      step_deploy_gcloud
    else
      echo "Invalid --mode: ${DEPLOY_MODE}" >&2; exit 2
    fi
    ;;
  verify-auth) step_verify_auth ;;
  all)
    step_iam
    if [[ "${DEPLOY_MODE}" == "adk" ]]; then
      step_deploy_adk
    else
      step_deploy_gcloud
    fi
    step_verify_auth
    ;;
  *) echo "Invalid --step: ${STEP}" >&2; exit 2 ;;
esac
