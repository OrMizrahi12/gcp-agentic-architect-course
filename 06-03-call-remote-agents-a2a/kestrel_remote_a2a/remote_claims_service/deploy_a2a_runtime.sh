#!/usr/bin/env bash
# Deploy Kestrel Claims A2A agent to Agent Runtime & bind least-priv IAM.
# Usage:
#   ./deploy_a2a_runtime.sh --step deploy|grant|verify|cleanup|all
#                           [--dry-run] [--local-parity]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
STATE_FILE="${LAB_DIR}/.remote_a2a_state.env"

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
LOCATION="${AGENT_RUNTIME_LOCATION:-${GOOGLE_CLOUD_LOCATION:-us-central1}}"
[[ "${LOCATION}" == "global" ]] && LOCATION="us-central1"
STAGING_BUCKET="${STAGING_BUCKET:-gs://${PROJECT_ID}-a2a-staging}"
CUSTOM_ROLE_ID="${CUSTOM_ROLE_ID:-kestrelAgentInvoker}"
CALLER_MEMBER="${CALLER_MEMBER:-}"

STEP="all"
DRY_RUN=0
LOCAL_PARITY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --step) STEP="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --local-parity) LOCAL_PARITY=1; shift ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] $*"
  else
    eval "$@"
  fi
}

load_state() {
  if [[ -f "$STATE_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$STATE_FILE"
  fi
  CLAIMS_ENGINE_ID="${CLAIMS_ENGINE_ID:-${ENGINE_ID:-<CLAIMS_ENGINE_ID>}}"
  CLAIMS_CARD_URL="${CLAIMS_CARD_URL:-${CARD_URL:-}}"
  EFFECTIVE_IDENTITY="${EFFECTIVE_IDENTITY:-}"
}

step_deploy() {
  echo "=== STEP 1: Deploy Kestrel Claims A2A Agent ==="
  if [[ "$LOCAL_PARITY" -eq 1 ]]; then
    echo "Mode: Local A2A parity (127.0.0.1:8002)"
    run_cmd "python3 ${LAB_DIR}/verify_remote_a2a.py --local-test"
    return
  fi
  echo "Project : ${PROJECT_ID} | Region: ${LOCATION}"
  echo "Wrapper : agentplatform.frameworks.A2aAgent (HTTP+JSON v1.0)"
  echo "Identity: types.IdentityType.AGENT_IDENTITY (per-agent SPIFFE)"
  echo "Note    : agents-cli parity -> agents-cli deploy --agent-identity"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] gcloud services enable aiplatform.googleapis.com \\"
    echo "          agentidentity.googleapis.com --project=${PROJECT_ID}"
    echo "[DRY-RUN] KESTREL_A2A_MODE=deploy python3 -m \\"
    echo "          remote_claims_service.a2a_app > .remote_a2a_state.env"
    echo "[DRY-RUN] Card URL pattern:"
    echo "  https://${LOCATION}-aiplatform.googleapis.com/v1beta1/\\"
    echo "  projects/${PROJECT_ID}/locations/${LOCATION}/\\"
    echo "  reasoningEngines/<ID>/a2a/v1/card"
  else
    gcloud services enable aiplatform.googleapis.com \
      agentidentity.googleapis.com --project="${PROJECT_ID}" --quiet
    local adk_pkg="google-adk[a2a]==2.15.1"
    local ap_pkg="google-cloud-agentplatform[adk,a2a]==2.10.0"
    (cd "${LAB_DIR}" && \
      GOOGLE_CLOUD_PROJECT="${PROJECT_ID}" \
      GOOGLE_CLOUD_LOCATION="global" \
      AGENT_RUNTIME_LOCATION="${LOCATION}" \
      STAGING_BUCKET="${STAGING_BUCKET}" \
      KESTREL_A2A_MODE=deploy \
      uv run --quiet --with "${adk_pkg}" --with "${ap_pkg}" \
      python3 -m remote_claims_service.a2a_app 2>/dev/null) \
      | grep -E '^[A-Z0-9_]+=' > "${STATE_FILE}"
    load_state
    echo "Engine  : ${CLAIMS_ENGINE_ID}"
    echo "Card URL:"
    echo "  ${CLAIMS_CARD_URL}"
    local unauth_code auth_code token
    unauth_code="$(curl -s -o /dev/null -w '%{http_code}' \
      "${CLAIMS_CARD_URL}" || true)"
    token="$(gcloud auth print-access-token)"
    auth_code="$(curl -s -o /dev/null -w '%{http_code}' \
      -H "Authorization: Bearer ${token}" \
      -H "X-Goog-User-Project: ${PROJECT_ID}" \
      "${CLAIMS_CARD_URL}" || true)"
    echo "Live card probe: ungranted ${unauth_code} | auth ${auth_code}"
    echo "Saved deployment metadata to .remote_a2a_state.env"
  fi
}

step_grant() {
  load_state
  echo "=== STEP 2: Grant Least-Privilege Caller IAM ==="
  local member="${CALLER_MEMBER}"
  if [[ -z "$member" && -n "$EFFECTIVE_IDENTITY" ]]; then
    member="principal://${EFFECTIVE_IDENTITY}"
  fi
  if [[ -z "$member" ]]; then
    member="principal://agents.global.proj-<PROJ_NUM>.system.id.goog/"
    member+="resources/aiplatform/projects/<PROJ_NUM>/locations/"
    member+="${LOCATION}/reasoningEngines/<DISPATCH_ENGINE_ID>"
  fi
  local role="projects/${PROJECT_ID}/roles/${CUSTOM_ROLE_ID}"
  local perms="aiplatform.reasoningEngines.query"
  perms+=",aiplatform.reasoningEngines.get"
  echo "1) Custom least-privilege role (query + get only):"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] gcloud iam roles create ${CUSTOM_ROLE_ID} \\"
    echo "  --project=${PROJECT_ID} --stage=GA --permissions=${perms}"
  else
    gcloud iam roles describe "${CUSTOM_ROLE_ID}" \
      --project="${PROJECT_ID}" >/dev/null 2>&1 || \
      gcloud iam roles create "${CUSTOM_ROLE_ID}" \
      --project="${PROJECT_ID}" --title='Kestrel Agent Invoker' \
      --stage=GA --permissions="${perms}" --quiet >/dev/null
    echo "   Role : ${role} (GA)"
    echo "   Perms: aiplatform.reasoningEngines.query, .get"
  fi

  echo "2) Resource-scoped binding on target Claims ReasoningEngine:"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] gcloud beta ai reasoning-engines \\"
    echo "  add-iam-policy-binding ${CLAIMS_ENGINE_ID} \\"
    echo "  --region=${LOCATION} --member='${member}' --role='${role}'"
  else
    local res="projects/${PROJECT_ID}/locations/${LOCATION}"
    res+="/reasoningEngines/${CLAIMS_ENGINE_ID}"
    local base="https://${LOCATION}-aiplatform.googleapis.com/v1beta1"
    local tok
    tok="$(gcloud auth print-access-token)"
    python3 - "${base}/${res}" "${tok}" "${role}" "${member}" <<'PYEOF'
import json, sys, urllib.request
base, tok, role, member = sys.argv[1:5]
hdrs = {
    "Authorization": f"Bearer {tok}",
    "Content-Type": "application/json",
}
req = urllib.request.Request(
    f"{base}:getIamPolicy", data=b"{}", headers=hdrs
)
pol = json.loads(urllib.request.urlopen(req, timeout=20).read())
bindings = pol.setdefault("bindings", [])
found = next((b for b in bindings if b.get("role") == role), None)
if found:
    if member not in found.setdefault("members", []):
        found["members"].append(member)
else:
    bindings.append({"role": role, "members": [member]})
body = json.dumps({"policy": pol}).encode()
req2 = urllib.request.Request(
    f"{base}:setIamPolicy", data=body, headers=hdrs
)
with urllib.request.urlopen(req2, timeout=20) as resp:
    print(
        "   CLI  : gcloud beta ai reasoning-engines"
        " add-iam-policy-binding"
    )
    eid = base.split("/")[-1]
    print(
        f"   API  : reasoningEngines/{eid}:setIamPolicy"
        f" -> {resp.status} OK"
    )
PYEOF
    echo "   Role  : ${role}"
    echo "   Member: ${member:0:64}"
    echo "           ${member:64}"
    grep -v '^CALLER_MEMBER=' "${STATE_FILE}" > "${STATE_FILE}.tmp" || true
    printf 'CALLER_MEMBER=%s\n' "${member}" >> "${STATE_FILE}.tmp"
    mv "${STATE_FILE}.tmp" "${STATE_FILE}"
  fi

  echo "3) Optional parity grants (reference):"
  echo "   Agent Registry discovery : roles/agentregistry.viewer"
  echo "   Cloud Run A2A target     : roles/run.invoker (+ OIDC ID token)"
}

step_verify() {
  load_state
  echo "=== STEP 3: Verify Coordinator -> Remote A2A Call ==="
  if [[ "$LOCAL_PARITY" -eq 1 || "$DRY_RUN" -eq 1 ]]; then
    run_cmd "python3 ${LAB_DIR}/verify_remote_a2a.py --local-test"
  else
    run_cmd "python3 ${LAB_DIR}/verify_remote_a2a.py --live \
      --card-url '${CLAIMS_CARD_URL}'"
  fi
}

step_cleanup() {
  echo "=== STEP 4: Clean Up Deployed A2A Resources ==="
  if [[ "$DRY_RUN" -eq 1 ]]; then
    "${LAB_DIR}/cleanup.sh" --dry-run
  else
    "${LAB_DIR}/cleanup.sh" --apply
  fi
}

case "$STEP" in
  deploy) step_deploy ;;
  grant) step_grant ;;
  verify) step_verify ;;
  cleanup) step_cleanup ;;
  all)
    step_deploy
    step_grant
    step_verify
    ;;
  *) echo "Unknown step: $STEP" >&2; exit 2 ;;
esac
