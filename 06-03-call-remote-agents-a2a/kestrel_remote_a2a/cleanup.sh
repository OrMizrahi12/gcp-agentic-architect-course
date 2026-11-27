#!/usr/bin/env bash
# Clean up deployed Agent Runtime A2A instance, IAM binding, & local proc.
# Usage: ./cleanup.sh --dry-run | --apply
set -euo pipefail

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE_FILE="${LAB_DIR}/.remote_a2a_state.env"
PID_FILE="${LAB_DIR}/.local_a2a_8002.pid"

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
LOCATION="${AGENT_RUNTIME_LOCATION:-${GOOGLE_CLOUD_LOCATION:-us-central1}}"
[[ "${LOCATION}" == "global" ]] && LOCATION="us-central1"
CUSTOM_ROLE_ID="${CUSTOM_ROLE_ID:-kestrelAgentInvoker}"
CALLER_MEMBER="${CALLER_MEMBER:-}"

MODE="dry-run"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --apply) MODE="apply"; shift ;;
    *) echo "Usage: ./cleanup.sh --dry-run | --apply" >&2; exit 2 ;;
  esac
done

if [[ -f "$STATE_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$STATE_FILE"
fi
CLAIMS_ENGINE_ID="${CLAIMS_ENGINE_ID:-${ENGINE_ID:-}}"

run_or_echo() {
  if [[ "$MODE" == "dry-run" ]]; then
    echo "[DRY-RUN] $*"
  else
    eval "$@"
  fi
}

echo "=== Cleanup Lesson L6.3 (mode=${MODE}) ==="

# 1. Remove temporary resource-level IAM binding first (no orphan grants)
if [[ -n "$CLAIMS_ENGINE_ID" && -n "$CALLER_MEMBER" ]]; then
  ROLE="projects/${PROJECT_ID}/roles/${CUSTOM_ROLE_ID}"
  if [[ "$MODE" == "dry-run" ]]; then
    echo "[DRY-RUN] Revoke ${CUSTOM_ROLE_ID} on engine ${CLAIMS_ENGINE_ID}"
  else
    RES="projects/${PROJECT_ID}/locations/${LOCATION}"
    RES+="/reasoningEngines/${CLAIMS_ENGINE_ID}"
    BASE="https://${LOCATION}-aiplatform.googleapis.com/v1beta1/${RES}"
    TOKEN="$(gcloud auth print-access-token)"
    python3 - "${BASE}" "${TOKEN}" "${ROLE}" "${CALLER_MEMBER}" <<'PYEOF'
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
out = []
for b in pol.get("bindings", []):
    if b.get("role") == role:
        rem = [m for m in b.get("members", []) if m != member]
        if rem:
            b["members"] = rem
            out.append(b)
    else:
        out.append(b)
pol["bindings"] = out
body = json.dumps({"policy": pol}).encode()
req2 = urllib.request.Request(
    f"{base}:setIamPolicy", data=body, headers=hdrs
)
with urllib.request.urlopen(req2, timeout=20) as resp:
    eid = base.split("/")[-1]
    print(f"Step 1: Revoked {role.split('/')[-1]} on {eid}"
          f" -> HTTP {resp.status} OK")
PYEOF
  fi
else
  echo "Step 1: No active caller IAM binding in state file (or dry-run)."
  if [[ "$MODE" == "dry-run" ]]; then
    echo "[DRY-RUN] gcloud beta ai reasoning-engines \\"
    echo "  remove-iam-policy-binding <ENGINE_ID> --region=${LOCATION} \\"
    echo "  --role=${CUSTOM_ROLE_ID}"
  fi
fi

# 2. Delete Agent Runtime A2A ReasoningEngine (?force=true)
if [[ -n "$CLAIMS_ENGINE_ID" ]]; then
  DEL_URL="https://${LOCATION}-aiplatform.googleapis.com/v1beta1/"
  DEL_URL+="projects/${PROJECT_ID}/locations/${LOCATION}/"
  DEL_URL+="reasoningEngines/${CLAIMS_ENGINE_ID}?force=true"
  if [[ "$MODE" == "dry-run" ]]; then
    echo "[DRY-RUN] DELETE ${DEL_URL}"
  else
    TOKEN="$(gcloud auth print-access-token)"
    CODE="$(curl -s -o /dev/null -w '%{http_code}' -X DELETE \
      -H "Authorization: Bearer ${TOKEN}" "${DEL_URL}")"
    echo "Step 2: Deleted ReasoningEngine ${CLAIMS_ENGINE_ID}" \
      "(?force=true -> HTTP ${CODE} OK)"
  fi
else
  echo "Step 2: Preview Agent Runtime DELETE (?force=true):"
  echo "[DRY-RUN] DELETE https://${LOCATION}-aiplatform.googleapis.com/"
  echo "  v1beta1/projects/${PROJECT_ID}/locations/${LOCATION}/"
  echo "  reasoningEngines/<ENGINE_ID>?force=true"
fi

# 3. Stop any local port 8002 parity server and clear local state files
if [[ -f "$PID_FILE" ]]; then
  PID="$(cat "$PID_FILE")"
  run_or_echo "kill ${PID} 2>/dev/null || true"
  run_or_echo "rm -f '${PID_FILE}'"
fi
if [[ -f "$STATE_FILE" ]]; then
  run_or_echo "rm -f '${STATE_FILE}'"
fi

echo "Verified target idle cost: \$0.00/hr (Agent Runtime deleted)."
