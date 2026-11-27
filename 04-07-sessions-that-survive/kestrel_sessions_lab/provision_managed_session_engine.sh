#!/usr/bin/env bash
# Provision (or reuse) a lightweight empty Agent Runtime instance for
# Agent Platform Managed Sessions — no agent code deployment needed!
#
# Usage:
#   ./provision_managed_session_engine.sh --dry-run
#   ./provision_managed_session_engine.sh
#   source .session_engine.env

set -euo pipefail

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
LOCATION="${SESSION_LOCATION:-us-central1}"
DISPLAY_NAME="kestrel-dispatch-sessions-l47"
ENV_FILE=".session_engine.env"
DRY_RUN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --project)
      PROJECT_ID="$2"
      shift 2
      ;;
    --location)
      LOCATION="$2"
      shift 2
      ;;
    --display-name)
      DISPLAY_NAME="$2"
      shift 2
      ;;
    --env-file)
      ENV_FILE="$2"
      shift 2
      ;;
    -h|--help)
      echo "Usage: $0 [--dry-run] [--project ID] [--location REGION]"
      echo "          [--display-name NAME] [--env-file PATH]"
      exit 0
      ;;
    *)
      echo "Unknown flag: $1" >&2
      exit 2
      ;;
  esac
done

BASE_URL="https://${LOCATION}-aiplatform.googleapis.com/v1beta1"
PARENT="projects/${PROJECT_ID}/locations/${LOCATION}"
ENGINES_URL="${BASE_URL}/${PARENT}/reasoningEngines"

echo "===================================================================="
echo "PROVISION AGENT PLATFORM SESSION STORE (NO CODE DEPLOYMENT)"
echo "===================================================================="
echo "Project      : ${PROJECT_ID}"
echo "Location     : ${LOCATION}"
echo "Display Name : ${DISPLAY_NAME}"
echo "Endpoint     : ${ENGINES_URL}"

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[DRY-RUN] Would check existing reasoningEngines by displayName."
  echo "[DRY-RUN] If missing, POST ${ENGINES_URL}"
  echo "[DRY-RUN]   Body: {\"displayName\":\"${DISPLAY_NAME}\"}"
  echo "[DRY-RUN] Would write AGENT_ENGINE_ID to ${ENV_FILE}"
  echo "[DRY-RUN] Idle empty session store cost: \$0.00/hr"
  exit 0
fi

TOKEN="$(gcloud auth print-access-token)"

# 1. Reuse existing engine with the same displayName if already present
EXISTING_JSON="$(
  curl -fsS \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${ENGINES_URL}"
)"

ENGINE_RESOURCE="$(
  python3 -c '
import json, sys
target = sys.argv[1]
data = json.load(sys.stdin)
for item in data.get("reasoningEngines", []):
    if item.get("displayName") == target:
        print(item.get("name", ""))
        break
' "${DISPLAY_NAME}" <<<"${EXISTING_JSON}"
)"

if [[ -n "${ENGINE_RESOURCE}" ]]; then
  ENGINE_ID="${ENGINE_RESOURCE##*/}"
  echo "[REUSED] Found existing engine: ${ENGINE_ID}"
else
  echo "[CREATE] Creating empty Agent Runtime instance for Sessions..."
  OP_JSON="$(
    curl -fsS -X POST \
      -H "Authorization: Bearer ${TOKEN}" \
      -H "x-goog-user-project: ${PROJECT_ID}" \
      -H "Content-Type: application/json; charset=utf-8" \
      -d "{\"displayName\":\"${DISPLAY_NAME}\"}" \
      "${ENGINES_URL}"
  )"

  OP_NAME="$(
    python3 -c 'import json,sys;print(json.load(sys.stdin).get("name",""))' \
      <<<"${OP_JSON}"
  )"
  if [[ -z "${OP_NAME}" ]]; then
    echo "ERROR: Unexpected create response (no operation name)." >&2
    exit 1
  fi
  echo "[WAIT  ] Polling operation ${OP_NAME##*/}..."

  POLL_URL="${BASE_URL}/${OP_NAME}"
  for _ in $(seq 1 40); do
    POLL_JSON="$(
      curl -fsS \
        -H "Authorization: Bearer ${TOKEN}" \
        -H "x-goog-user-project: ${PROJECT_ID}" \
        "${POLL_URL}"
    )"
    DONE_FLAG="$(
      python3 -c 'import json,sys;print(bool(json.load(sys.stdin).get("done")))' \
        <<<"${POLL_JSON}"
    )"
    if [[ "${DONE_FLAG}" == "True" ]]; then
      ENGINE_RESOURCE="$(
        python3 -c '
import json, sys
d = json.load(sys.stdin)
if "error" in d:
    print("ERROR:" + str(d["error"]), file=sys.stderr)
    sys.exit(1)
print(d.get("response", {}).get("name", ""))
' <<<"${POLL_JSON}"
      )"
      break
    fi
    sleep 2
  done

  if [[ -z "${ENGINE_RESOURCE}" ]]; then
    echo "ERROR: Timed out waiting for Agent Runtime creation." >&2
    exit 1
  fi
  ENGINE_ID="${ENGINE_RESOURCE##*/}"
  echo "[READY ] Created empty Agent Runtime engine: ${ENGINE_ID}"
fi

cat > "${ENV_FILE}" <<EOF
export AGENT_ENGINE_ID="${ENGINE_ID}"
export SESSION_LOCATION="${LOCATION}"
export GOOGLE_CLOUD_PROJECT="${PROJECT_ID}"
export AGENT_ENGINE_RESOURCE="${ENGINE_RESOURCE}"
EOF

echo "[SAVED ] Wrote ${ENV_FILE}"
echo "export AGENT_ENGINE_ID=${ENGINE_ID}"
echo "[NEXT  ] Run: source ${ENV_FILE}"
