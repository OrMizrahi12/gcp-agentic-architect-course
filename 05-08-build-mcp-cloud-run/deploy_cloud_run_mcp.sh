#!/usr/bin/env bash
# Deploy Kestrel's private Claims & Customs MCP server to Cloud Run.
#
# Usage:
#   ./deploy_cloud_run_mcp.sh --step build|deploy|iam|verify-403|test|cleanup|all
#                             [--ingress-mode internal|all-iam]
#                             [--dry-run]
#
# Security defaults:
#   - --no-allow-unauthenticated (requires roles/run.invoker + OIDC ID token)
#   - --ingress=internal by default (blocks external internet BEFORE IAM -> 404)
#   - Optional --ingress-mode all-iam sets --ingress=all WITH
#     --no-allow-unauthenticated for laptop demos outside a VPC (proves 403
#     unauthenticated vs 200 with OIDC ID token, or via gcloud run services proxy)
#   - Dedicated least-privilege runtime SA + --min-instances=0 ($0.00/hr idle)
#   - All IAM bindings use --condition=None --format=none --quiet (zero raw email dumps)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"
PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
REGION="${REGION:-us-central1}"
AR_REPO="${AR_REPO:-kestrel-mcp}"
SERVICE_NAME="${SERVICE_NAME:-kestrel-claims-mcp}"
RUNTIME_SA_NAME="${RUNTIME_SA_NAME:-kestrel-claims-mcp-sa}"
RUNTIME_SA="${RUNTIME_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
SECRET_NAME="${SECRET_NAME:-kestrel-internal-api-key}"
IMAGE_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/${SERVICE_NAME}:v1"
ENV_FILE="${SCRIPT_DIR}/.mcp_deploy.env"
BUILD_LOG="/tmp/L5.8-cloudbuild.log"

STEP="all"
INGRESS_MODE="internal"
DRY_RUN="false"

usage() {
  cat <<'EOF'
Usage: ./deploy_cloud_run_mcp.sh [options]

Options:
  --step <name>           build | deploy | iam | verify-403 | test | cleanup | all
  --ingress-mode <mode>   internal (default, production VPC perimeter -> 404 ext)
                          all-iam  (laptop/no-VPC demo, IAM-locked -> 403 unauth)
  --dry-run               Print commands without modifying Google Cloud
  -h, --help              Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --step) STEP="$2"; shift 2 ;;
    --ingress-mode) INGRESS_MODE="$2"; shift 2 ;;
    --dry-run) DRY_RUN="true"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

case "${INGRESS_MODE}" in
  internal) INGRESS_FLAG="internal" ;;
  all-iam)  INGRESS_FLAG="all" ;;
  *)
    echo "Invalid --ingress-mode '${INGRESS_MODE}' (use internal or all-iam)" >&2
    exit 2
    ;;
esac

load_service_url() {
  if [[ -n "${KESTREL_MCP_SERVICE_URL:-}" ]]; then
    echo "${KESTREL_MCP_SERVICE_URL}"
    return
  fi
  if [[ -f "${ENV_FILE}" ]]; then
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
    if [[ -n "${KESTREL_MCP_SERVICE_URL:-}" ]]; then
      echo "${KESTREL_MCP_SERVICE_URL}"
      return
    fi
  fi
  if [[ "${DRY_RUN}" == "true" ]]; then
    echo "https://${SERVICE_NAME}-example.${REGION}.run.app"
    return
  fi
  gcloud run services describe "${SERVICE_NAME}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --format="value(status.url)"
}

resolve_caller_member() {
  if [[ -n "${CALLER_MEMBER:-}" ]]; then
    echo "${CALLER_MEMBER}"
    return
  fi
  if [[ "${DRY_RUN}" == "true" ]]; then
    echo "user:developer@example.com"
    return
  fi
  local active_acct
  active_acct="$(gcloud config get-value account 2>/dev/null || true)"
  if [[ "${active_acct}" == *".gserviceaccount.com" ]]; then
    echo "serviceAccount:${active_acct}"
  else
    echo "user:${active_acct}"
  fi
}

step_build() {
  echo "=== [1/5] Enable APIs, Artifact Registry & Cloud Build ==="
  if [[ "${DRY_RUN}" == "true" ]]; then
    echo "[DRY-RUN] gcloud services enable run, artifactregistry, cloudbuild, secretmanager"
    echo "[DRY-RUN] gcloud artifacts repositories create ${AR_REPO} --location=${REGION}"
    echo "[DRY-RUN] gcloud builds submit ./server --region=${REGION} -> ${AR_REPO}/${SERVICE_NAME}:v1"
    return
  fi

  gcloud services enable \
    run.googleapis.com \
    artifactregistry.googleapis.com \
    cloudbuild.googleapis.com \
    secretmanager.googleapis.com \
    --project="${PROJECT_ID}" --quiet >/dev/null 2>&1
  echo "[OK     ] GCP APIs enabled (${PROJECT_ID})."

  if ! gcloud artifacts repositories describe "${AR_REPO}" \
      --project="${PROJECT_ID}" --location="${REGION}" >/dev/null 2>&1; then
    echo "[RUN    ] Creating Artifact Registry repo '${AR_REPO}' (${REGION})..."
    gcloud artifacts repositories create "${AR_REPO}" \
      --project="${PROJECT_ID}" \
      --location="${REGION}" \
      --repository-format=docker \
      --description="Kestrel Couriers custom MCP server images" \
      --quiet >/dev/null 2>&1
    echo "[OK     ] Created Artifact Registry repo '${AR_REPO}'."
  else
    echo "[SKIP   ] Artifact Registry repo '${AR_REPO}' already exists."
  fi

  echo "[BUILD  ] Submitting ./server to Cloud Build (${REGION})..."
  if ! gcloud builds submit ./server \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --tag="${IMAGE_URI}" \
      --suppress-logs \
      --format="value(id,status)" \
      --quiet >"${BUILD_LOG}" 2>&1; then
    echo "[FAIL   ] Cloud Build failed (see ${BUILD_LOG})." >&2
    tail -n 15 "${BUILD_LOG}" >&2 || true
    exit 1
  fi
  local build_line build_id
  build_line="$(tail -n 1 "${BUILD_LOG}" || true)"
  build_id="$(awk '{print $1}' <<<"${build_line}")"
  echo "[OK     ] Cloud Build SUCCESS (${build_id:-ok}) -> ${AR_REPO}/${SERVICE_NAME}:v1"
}

step_iam() {
  echo "=== [2/5] Dedicated least-privilege runtime SA & Secret Manager ==="
  if [[ "${DRY_RUN}" == "true" ]]; then
    echo "[DRY-RUN] gcloud iam service-accounts create ${RUNTIME_SA_NAME} --project=${PROJECT_ID}"
    echo "[DRY-RUN] gcloud secrets create ${SECRET_NAME} --replication-policy=automatic"
    echo "[DRY-RUN] Bind roles/secretmanager.secretAccessor to ${RUNTIME_SA_NAME}"
    echo "[DRY-RUN] Bind roles/run.invoker on ${SERVICE_NAME} to user:developer@example.com"
    return
  fi

  if ! gcloud iam service-accounts describe "${RUNTIME_SA}" \
      --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud iam service-accounts create "${RUNTIME_SA_NAME}" \
      --project="${PROJECT_ID}" \
      --display-name="Kestrel Claims MCP Runtime SA" \
      --format=none --quiet >/dev/null 2>&1
    echo "[OK     ] Created runtime service account '${RUNTIME_SA_NAME}'."
    sleep 3
  else
    echo "[SKIP   ] Runtime service account '${RUNTIME_SA_NAME}' already exists."
  fi

  if ! gcloud secrets describe "${SECRET_NAME}" \
      --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud secrets create "${SECRET_NAME}" \
      --project="${PROJECT_ID}" \
      --replication-policy=automatic \
      --quiet >/dev/null 2>&1
    printf 'kestrel-lab-internal-api-token-v1' | \
      gcloud secrets versions add "${SECRET_NAME}" \
        --project="${PROJECT_ID}" --data-file=- --quiet >/dev/null 2>&1
    echo "[OK     ] Created Secret Manager secret '${SECRET_NAME}' (v1)."
  else
    echo "[SKIP   ] Secret Manager secret '${SECRET_NAME}' already exists."
  fi

  local attempt
  for attempt in 1 2 3; do
    if gcloud secrets add-iam-policy-binding "${SECRET_NAME}" \
        --project="${PROJECT_ID}" \
        --member="serviceAccount:${RUNTIME_SA}" \
        --role="roles/secretmanager.secretAccessor" \
        --condition=None --format=none --quiet >/dev/null 2>&1; then
      break
    fi
    if [[ "${attempt}" -eq 3 ]]; then
      echo "[FAIL   ] Could not bind secretAccessor to ${RUNTIME_SA_NAME}" >&2
      exit 1
    fi
    sleep 3
  done
  echo "[OK     ] Bound roles/secretmanager.secretAccessor to ${RUNTIME_SA_NAME}."

  if gcloud run services describe "${SERVICE_NAME}" \
      --project="${PROJECT_ID}" --region="${REGION}" >/dev/null 2>&1; then
    local caller_member
    caller_member="$(resolve_caller_member)"
    gcloud run services add-iam-policy-binding "${SERVICE_NAME}" \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --member="${caller_member}" \
      --role="roles/run.invoker" \
      --condition=None --format=none --quiet >/dev/null 2>&1
    echo "[OK     ] Bound roles/run.invoker on '${SERVICE_NAME}' to active caller."
  else
    echo "[NOTE   ] roles/run.invoker applies after Cloud Run service deploy."
  fi
}

step_deploy() {
  echo "=== [3/5] Deploy private stateless MCP server to Cloud Run ==="
  echo "Ingress mode: ${INGRESS_MODE} (--ingress=${INGRESS_FLAG})"
  if [[ "${INGRESS_FLAG}" == "internal" ]]; then
    echo "Production perimeter: external internet blocked BEFORE IAM (HTTP 404)."
    echo "Call from VPC/Agent Runtime/Cloud Run Direct VPC Egress."
  else
    echo "Demo IAM-only perimeter: --no-allow-unauthenticated enforced (HTTP 403)."
    echo "Local tunnel: gcloud run services proxy ${SERVICE_NAME} --region=${REGION}"
  fi

  if [[ "${DRY_RUN}" == "true" ]]; then
    echo "[DRY-RUN] gcloud run deploy ${SERVICE_NAME} --region=${REGION}"
    echo "          --image=${AR_REPO}/${SERVICE_NAME}:v1 --port=8080"
    echo "          --min-instances=0 --max-instances=5 --concurrency=40"
    echo "          --no-allow-unauthenticated --ingress=${INGRESS_FLAG}"
    echo "          --service-account=${RUNTIME_SA_NAME}"
    echo "          --set-env-vars=FASTMCP_STATELESS_HTTP=true"
    echo "          --set-secrets=KESTREL_INTERNAL_API_TOKEN=${SECRET_NAME}:latest"
    return
  fi

  echo "[RUN    ] gcloud run deploy ${SERVICE_NAME} (--no-allow-unauthenticated)"
  gcloud run deploy "${SERVICE_NAME}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --image="${IMAGE_URI}" \
    --port=8080 \
    --cpu=1 \
    --memory=512Mi \
    --min-instances=0 \
    --max-instances=5 \
    --concurrency=40 \
    --timeout=60 \
    --no-allow-unauthenticated \
    --ingress="${INGRESS_FLAG}" \
    --service-account="${RUNTIME_SA}" \
    --set-env-vars="FASTMCP_STATELESS_HTTP=true" \
    --set-secrets="KESTREL_INTERNAL_API_TOKEN=${SECRET_NAME}:latest" \
    --quiet

  local url caller_member
  url="$(gcloud run services describe "${SERVICE_NAME}" \
    --project="${PROJECT_ID}" --region="${REGION}" \
    --format='value(status.url)')"
  cat > "${ENV_FILE}" <<EOF
export KESTREL_MCP_SERVICE_URL="${url}"
export PROJECT_ID="${PROJECT_ID}"
export REGION="${REGION}"
EOF
  caller_member="$(resolve_caller_member)"
  gcloud run services add-iam-policy-binding "${SERVICE_NAME}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --member="${caller_member}" \
    --role="roles/run.invoker" \
    --condition=None --format=none --quiet >/dev/null 2>&1
  echo "[OK     ] Bound roles/run.invoker on '${SERVICE_NAME}' to active caller."
  echo "[OK     ] Saved SERVICE_URL=${url} to .mcp_deploy.env"
}

step_verify_403() {
  echo "=== [4/5] Prove unauthenticated access is blocked ==="
  local url
  url="$(load_service_url)"
  local payload='{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'

  if [[ "${DRY_RUN}" == "true" ]]; then
    echo "[DRY-RUN] POST ${url}/mcp (no Authorization header)"
    if [[ "${INGRESS_FLAG}" == "internal" ]]; then
      echo "Expected external (--ingress=internal): HTTP 404 (pre-IAM block)"
    else
      echo "Expected unauth (--no-allow-unauthenticated): HTTP 403 Forbidden"
    fi
    return
  fi

  local code
  code="$(curl -s -o /dev/null -w '%{http_code}' \
    -X POST "${url}/mcp" \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -d "${payload}")"
  echo "Unauthenticated POST ${url}/mcp -> HTTP ${code}"
  if [[ "${code}" == "403" ]]; then
    echo "PASS: Cloud Run IAM blocked unauthenticated caller (403 Forbidden)."
  elif [[ "${code}" == "404" ]]; then
    echo "PASS: --ingress=internal blocked external caller before IAM (404)."
  else
    echo "FAIL: Expected HTTP 403 or 404, got ${code}!" >&2
    exit 1
  fi
}

step_test() {
  echo "=== [5/5] Authenticated OIDC ID token + ADK McpToolset test ==="
  local url
  url="$(load_service_url)"
  if [[ "${DRY_RUN}" == "true" ]]; then
    echo "[DRY-RUN] python3 ./verify_mcp_call.py --remote-url ${url}"
    return
  fi
  python3 ./verify_mcp_call.py --remote-url "${url}"
}

step_cleanup() {
  if [[ "${DRY_RUN}" == "true" ]]; then
    "${SCRIPT_DIR}/cleanup.sh" --dry-run
  else
    "${SCRIPT_DIR}/cleanup.sh" --apply
  fi
}

case "${STEP}" in
  build)      step_build ;;
  iam)        step_iam ;;
  deploy)     step_deploy ;;
  verify-403) step_verify_403 ;;
  test)       step_test ;;
  cleanup)    step_cleanup ;;
  all)
    step_build
    step_iam
    step_deploy
    step_verify_403
    step_test
    ;;
  *)
    echo "Unknown --step '${STEP}'" >&2
    usage
    exit 2
    ;;
esac
