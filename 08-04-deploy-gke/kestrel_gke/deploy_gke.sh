#!/usr/bin/env bash
# Deploy Kestrel Dispatch to GKE Autopilot with direct Workload Identity
# Federation for GKE (zero static JSON keys, private ClusterIP service).
#
# Usage:
#   ./deploy_gke.sh [--dry-run] [apis|cluster|iam|build|apply|verify|all]
set -euo pipefail

DRY_RUN=false
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=true
  shift
fi
ACTION="${1:-all}"

PROJECT_ID="${PROJECT_ID:-${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}}"
REGION="${REGION:-${GOOGLE_CLOUD_LOCATION:-us-central1}}"
if [[ "$REGION" == "global" ]]; then REGION="us-central1"; fi
CLUSTER_NAME="${CLUSTER_NAME:-kestrel-dispatch-ap}"
AR_REPO="${AR_REPO:-kestrel-agents}"
IMAGE_TAG="${IMAGE_TAG:-v1}"
NAMESPACE="${NAMESPACE:-kestrel-agents}"
KSA_NAME="${KSA_NAME:-dispatch-agent-ksa}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

IMAGE_HOST="${REGION}-docker.pkg.dev"
IMAGE_URI="${IMAGE_HOST}/${PROJECT_ID}/${AR_REPO}/kestrel-dispatch"
IMAGE_URI="${IMAGE_URI}:${IMAGE_TAG}"

run_cmd() {
  if [[ "$DRY_RUN" == "true" ]]; then
    printf '[dry-run] %s\n' "$*"
  else
    "$@"
  fi
}

resolve_project_number() {
  if [[ -n "${PROJECT_NUMBER:-}" ]]; then
    printf '%s\n' "$PROJECT_NUMBER"
    return
  fi
  if [[ "$DRY_RUN" == "true" ]]; then
    printf '%s\n' "123456789012"
    return
  fi
  gcloud projects describe "$PROJECT_ID" \
    --format='value(projectNumber)'
}

build_wif_member() {
  local pnum="$1"
  local pool="${PROJECT_ID}.svc.id.goog"
  local base="principal://iam.googleapis.com/projects/${pnum}"
  local path="locations/global/workloadIdentityPools/${pool}"
  local subj="subject/ns/${NAMESPACE}/sa/${KSA_NAME}"
  printf '%s/%s/%s\n' "$base" "$path" "$subj"
}

step_apis() {
  echo "==> [1/6] Enabling Google Cloud APIs in ${PROJECT_ID}"
  run_cmd gcloud services enable \
    container.googleapis.com \
    artifactregistry.googleapis.com \
    cloudbuild.googleapis.com \
    aiplatform.googleapis.com \
    iamcredentials.googleapis.com \
    --project="$PROJECT_ID" \
    --quiet
}

step_cluster() {
  echo "==> [2/6] Creating GKE Autopilot cluster ${CLUSTER_NAME}"
  # Workload Identity Federation & Dataplane V2 are enabled by default
  # on GKE Autopilot (unlike Standard, which needs --workload-pool).
  run_cmd gcloud container clusters create-auto "$CLUSTER_NAME" \
    --location="$REGION" \
    --project="$PROJECT_ID" \
    --enable-private-nodes \
    --quiet
  run_cmd gcloud container clusters get-credentials "$CLUSTER_NAME" \
    --location="$REGION" \
    --project="$PROJECT_ID"
}

step_iam() {
  echo "==> [3/6] Binding direct Workload Identity Federation IAM role"
  local pnum wif_member
  pnum="$(resolve_project_number)"
  wif_member="$(build_wif_member "$pnum")"
  echo "    Principal: ${wif_member}"
  echo "    Role:      roles/aiplatform.user (0 static JSON keys)"
  run_cmd gcloud projects add-iam-policy-binding \
    "$PROJECT_ID" \
    --role="roles/aiplatform.user" \
    --member="$wif_member" \
    --condition=None \
    --format=none \
    --quiet
  if [[ "$DRY_RUN" != "true" ]]; then
    echo "[OK] Direct WIF IAM policy binding active."
  fi
}

step_build() {
  echo "==> [4/6] Building & pushing image ${IMAGE_URI}"
  if [[ "$DRY_RUN" == "true" ]]; then
    run_cmd gcloud artifacts repositories create "$AR_REPO" \
      --repository-format=docker \
      --location="$REGION" \
      --project="$PROJECT_ID"
  else
    gcloud artifacts repositories describe "$AR_REPO" \
      --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1 \
      || gcloud artifacts repositories create "$AR_REPO" \
        --repository-format=docker \
        --location="$REGION" \
        --project="$PROJECT_ID" \
        --quiet
  fi
  run_cmd gcloud builds submit "$SCRIPT_DIR" \
    --tag="$IMAGE_URI" \
    --project="$PROJECT_ID" \
    --quiet
}

step_apply() {
  echo "==> [5/6] Applying hardened Kubernetes manifests"
  local tmp_dir
  tmp_dir="$(mktemp -d)"
  cleanup_tmp() {
    rm -f "${tmp_dir}/deployment.yaml"
    rmdir "$tmp_dir" 2>/dev/null || true
  }
  trap cleanup_tmp RETURN
  sed \
    -e "s|IMAGE_URI_PLACEHOLDER|${IMAGE_URI}|g" \
    -e "s|PROJECT_ID_PLACEHOLDER|${PROJECT_ID}|g" \
    -e "s|REGION_PLACEHOLDER|${REGION}|g" \
    "${SCRIPT_DIR}/manifests/deployment.yaml" \
    > "${tmp_dir}/deployment.yaml"

  run_cmd kubectl apply -f "${SCRIPT_DIR}/manifests/namespace.yaml"
  run_cmd kubectl apply -f "${SCRIPT_DIR}/manifests/serviceaccount.yaml"
  run_cmd kubectl apply -f "${SCRIPT_DIR}/manifests/networkpolicy.yaml"
  run_cmd kubectl apply -f "${tmp_dir}/deployment.yaml"
  run_cmd kubectl apply -f "${SCRIPT_DIR}/manifests/service.yaml"
  run_cmd kubectl apply -f "${SCRIPT_DIR}/manifests/hpa.yaml"
  run_cmd kubectl rollout status deployment/kestrel-dispatch \
    -n "$NAMESPACE" --timeout=420s
  if [[ "$DRY_RUN" != "true" ]]; then
    kubectl get pods,hpa -n "$NAMESPACE"
  fi
}

step_verify() {
  echo "==> [6/6] Verifying Autopilot pods, WIF & private dispatch call"
  run_cmd kubectl get pods,svc,hpa,networkpolicy -n "$NAMESPACE"
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "WIF KSA: ${KSA_NAME} (direct principal, 0 static keys)"
    echo "[dry-run] kubectl port-forward svc/kestrel-dispatch 8080:80"
    echo "[dry-run] curl -sf http://127.0.0.1:8080/health"
    echo "[dry-run] curl -sf http://127.0.0.1:8080/list-apps"
    echo "[dry-run] POST /run_sse -> Parcel KST-4082 delay & credit"
    return
  fi

  local ksa_ann
  ksa_ann="$(kubectl get sa "$KSA_NAME" -n "$NAMESPACE" \
    -o jsonpath='{.metadata.annotations}' 2>/dev/null || true)"
  if echo "$ksa_ann" | grep -q "iam.gke.io"; then
    echo "WIF KSA: ${KSA_NAME} (unexpected iam.gke.io annotation!)"
    return 1
  fi
  echo "WIF KSA: ${KSA_NAME} (direct principal, 0 JSON keys)"

  kubectl port-forward -n "$NAMESPACE" \
    svc/kestrel-dispatch 8080:80 >/tmp/kestrel-pf.log 2>&1 &
  local pf_pid=$!
  trap 'kill "$pf_pid" 2>/dev/null || true
        wait "$pf_pid" 2>/dev/null || true' RETURN

  local health="" apps="" i
  for i in $(seq 1 15); do
    if health="$(curl -sf http://127.0.0.1:8080/health 2>/dev/null)"; then
      break
    fi
    sleep 1
  done
  if [[ -z "$health" ]]; then
    echo "[ERR] port-forward /health did not respond"
    return 1
  fi
  apps="$(curl -sf http://127.0.0.1:8080/list-apps)"
  echo "GET /health    -> ${health}"
  echo "GET /list-apps -> ${apps}"

  local sid sse_raw attempt
  for attempt in 1 2; do
    sid="s-$(date +%s)-${attempt}"
    local sess_url="http://127.0.0.1:8080/apps/kestrel_dispatch"
    sess_url+="/users/ops/sessions/${sid}"
    curl -sf -X POST "$sess_url" \
      -H "Content-Type: application/json" -d '{}' >/dev/null
    local payload
    payload="{\"app_name\":\"kestrel_dispatch\",\"user_id\":\"ops\","
    payload+="\"session_id\":\"${sid}\",\"streaming\":false,"
    payload+="\"new_message\":{\"role\":\"user\",\"parts\":["
    payload+="{\"text\":\"Check parcel KST-4082 and any delay credit.\"}]}}"
    sse_raw="$(curl -sf -X POST "http://127.0.0.1:8080/run_sse" \
      -H "Content-Type: application/json" -d "$payload")"
    if echo "$sse_raw" | grep -q "KST-4082"; then
      break
    fi
    sleep 3
  done

  HEALTH_JSON="$health" APPS_JSON="$apps" SSE_RAW="$sse_raw" \
    OUT_JSON="${SCRIPT_DIR}/live-gke-verify.json" \
    CLUSTER_NAME="$CLUSTER_NAME" REGION="$REGION" \
    python3 - <<'PY'
import json, os, re, textwrap

events, tools, texts = [], [], []
for line in os.environ["SSE_RAW"].splitlines():
    if line.startswith("data: "):
        ev = json.loads(line[6:])
        events.append(ev)
        for p in ev.get("content", {}).get("parts", []):
            if "functionCall" in p:
                tools.append(p["functionCall"]["name"])
            if "text" in p and p["text"].strip():
                texts.append(p["text"].strip())
raw_reply = " ".join(" ".join(texts).split())
clean_reply = re.sub(r"\*+", "", raw_reply)
clean_reply = " ".join(clean_reply.split())
receipt = {
    "cluster": os.environ["CLUSTER_NAME"],
    "region": os.environ["REGION"],
    "health": json.loads(os.environ["HEALTH_JSON"]),
    "apps": json.loads(os.environ["APPS_JSON"]),
    "tools_called": tools,
    "reply": clean_reply,
    "events_count": len(events),
}
with open(os.environ["OUT_JSON"], "w", encoding="utf-8") as fh:
    json.dump(receipt, fh, indent=2)
print("POST /run_sse  -> tools:", ", ".join(tools) or "none")
if not clean_reply:
    raise SystemExit("Empty Dispatch reply from /run_sse")
for idx, ln in enumerate(textwrap.wrap(clean_reply, width=64)[:3]):
    pfx = "Dispatch -> " if idx == 0 else "            "
    print(f"{pfx}{ln}")
PY
}

case "$ACTION" in
  apis)    step_apis ;;
  cluster) step_cluster ;;
  iam)     step_iam ;;
  build)   step_build ;;
  apply)   step_apply ;;
  verify)  step_verify ;;
  all)
    step_apis
    step_cluster
    step_iam
    step_build
    step_apply
    step_verify
    ;;
  *)
    echo "Usage: $0 [--dry-run] [apis|cluster|iam|build|apply|verify|all]"
    exit 2
    ;;
esac
