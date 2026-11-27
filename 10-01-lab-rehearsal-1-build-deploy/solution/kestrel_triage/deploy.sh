#!/usr/bin/env bash
# Kestrel Triage timed Part 2 deploy & smoke script (ADK 2.15.1 / CLI 1.16)
# Supports: --method agents-cli|adk  --dry-run  --smoke  --project  --region
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
METHOD="${DEPLOY_METHOD:-agents-cli}"
DRY_RUN=0
RUN_SMOKE=0
PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
REGION="${GOOGLE_CLOUD_LOCATION:-us-central1}"
DISPLAY_NAME="kestrel-triage-rehearsal"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --method) METHOD="${2:?missing method}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --smoke) RUN_SMOKE=1; shift ;;
    --project) PROJECT_ID="${2:?missing project}"; shift 2 ;;
    --region) REGION="${2:?missing region}"; shift 2 ;;
    -h|--help)
      echo "Usage: ./deploy.sh [--method agents-cli|adk] [--dry-run]"
      exit 0
      ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

run_smoke_check() {
  echo "=== [R6] Kestrel Triage Smoke Query Verification ==="
  PYTHONPATH="$(dirname "$SCRIPT_DIR")" python3 - <<'PY'
from kestrel_triage.agent import run_local_smoke_check

res = run_local_smoke_check()
if not res["ok"]:
    raise SystemExit(f"SMOKE_FAIL: {res}")
print("SMOKE_OK: stages    =", ",".join(res["stages"]))
print("SMOKE_OK: $35 HITL  =", res["auto_credit_hitl"], "(auto-approved)")
print("SMOKE_OK: $75 HITL  =", res["over_cap_hitl"], "(paused > $50)")
print("SMOKE_OK: writes    =", res["ledger_writes"], "(idempotent=True)")
print("SMOKE_OK: llm_limit =", res["max_llm_calls"], "resumable=True")
PY
}

if [[ "$RUN_SMOKE" -eq 1 ]]; then
  run_smoke_check
  exit 0
fi

echo "=== [R5] Deploy kestrel_triage to Agent Runtime (${METHOD}) ==="
echo "Project: ${PROJECT_ID} | Region: ${REGION}"
echo "Name:    ${DISPLAY_NAME}"

case "$METHOD" in
  agents-cli)
    CMD=(
      agents-cli deploy
      -d agent_runtime
      --agent-identity
      --min-instances 0
      --max-instances 5
      --cpu 2
      --memory 4Gi
      --concurrency 8
      --env-vars GOOGLE_GENAI_USE_ENTERPRISE=TRUE
      --project "$PROJECT_ID"
      --region "$REGION"
    )
    ;;
  adk)
    # ADK 2.15.1 reads .agent_engine_config.json automatically and
    # omits deprecated staging-bucket flags.
    CMD=(
      adk deploy agent_engine
      --project="$PROJECT_ID"
      --region="$REGION"
      --display_name="$DISPLAY_NAME"
      "$SCRIPT_DIR"
    )
    ;;
  *)
    echo "ERROR: Unsupported method '${METHOD}' (agents-cli|adk)." >&2
    exit 2
    ;;
esac

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[DRY-RUN] Config: .agent_engine_config.json"
  echo "[DRY-RUN] Command:"
  if [[ "$METHOD" == "agents-cli" ]]; then
    echo "  agents-cli deploy -d agent_runtime --agent-identity \\"
    echo "    --min-instances 0 --max-instances 5 --cpu 2 --memory 4Gi \\"
    echo "    --concurrency 8 \\"
    echo "    --env-vars GOOGLE_GENAI_USE_ENTERPRISE=TRUE \\"
    echo "    --project ${PROJECT_ID} --region ${REGION}"
  else
    echo "  adk deploy agent_engine --project=${PROJECT_ID} \\"
    echo "    --region=${REGION} --display_name=${DISPLAY_NAME} ."
  fi
  run_smoke_check
  exit 0
fi

"${CMD[@]}"
run_smoke_check
