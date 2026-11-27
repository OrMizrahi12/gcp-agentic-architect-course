#!/usr/bin/env bash
# Fixed IAM & deploy script (Bug 3: two-step AGENT_IDENTITY with
# principal://<effectiveIdentity>, secret-level secretAccessor,
# aiplatform.user, cloudtrace.agent, --no-allow-unauthenticated,
# and persistent --session_service_uri).
# Usage: ./fix_iam.sh [--dry-run | --apply]
set -euo pipefail

MODE="dry-run"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --apply)   MODE="apply"; shift ;;
    *)
      echo "Usage: $0 [--dry-run | --apply]" >&2
      exit 2
      ;;
  esac
done

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
PROJ_NUM="${PROJ_NUM:-100100200300}"
REGION="${REGION:-us-central1}"
AGENT_ID="${AGENT_ID:-4096}"
SECRET_NAME="${SECRET_NAME:-kestrel-customs-broker-key}"
SESSION_URI="${SESSION_URI:-agentengine://${AGENT_ID}}"

TRUST="agents.global.proj-${PROJ_NUM}.system.id.goog"
RES="resources/aiplatform/projects/${PROJ_NUM}"
SUB="locations/${REGION}/reasoningEngines/${AGENT_ID}"
EFF_ID="${TRUST}/${RES}/${SUB}"
MEMBER="principal://${EFF_ID}"

run_cmd() {
  if [[ "${MODE}" == "apply" ]]; then
    "$@"
  else
    local cmd="$1"
    shift
    echo "  [DRY-RUN] ${cmd} \\"
    local total=$#
    local i=0
    for arg in "$@"; do
      i=$((i + 1))
      local disp="${arg}"
      if [[ "${#disp}" -gt 66 ]]; then
        disp="${disp:0:44}...${disp: -18}"
      fi
      if [[ "${i}" -lt "${total}" ]]; then
        echo "    ${disp} \\"
      else
        echo "    ${disp}"
      fi
    done
  fi
}

echo "=== Fixed Two-Step AGENT_IDENTITY IAM & Deploy (${MODE}) ==="
echo "Step 1: Agent created with AGENT_IDENTITY (no secret_env yet)"
echo "Step 2: Bind least-privilege roles to principal://<effectiveId>"

run_cmd gcloud secrets add-iam-policy-binding "${SECRET_NAME}" \
  --project="${PROJECT_ID}" \
  --member="${MEMBER}" \
  --role="roles/secretmanager.secretAccessor"

run_cmd gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="${MEMBER}" \
  --role="roles/aiplatform.user"

run_cmd gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="${MEMBER}" \
  --role="roles/cloudtrace.agent"

echo "Step 3: Patch agent secret_env after secretAccessor is bound"
echo "Step 4: Deploy private Cloud Run fallback with durable sessions"

run_cmd adk deploy cloud_run \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --service_name="kestrel-customs-escalation" \
  --session_service_uri="${SESSION_URI}" \
  --otel_to_cloud \
  fixed \
  -- --no-allow-unauthenticated
