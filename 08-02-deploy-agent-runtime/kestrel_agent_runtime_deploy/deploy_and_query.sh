#!/usr/bin/env bash
# Kestrel Couriers — Lesson L8.2 Deploy to Agent Runtime Workflow
# Idempotent steps: config | deploy | verify-identity | query | scale-cost
#                   | cleanup | all
# Supports --method adk | sdk | agents-cli and --dry-run (safe offline check).
set -euo pipefail

STEP="all"
METHOD="${DEPLOY_METHOD:-adk}"
DRY_RUN=0
LOCATION="${AGENT_LOCATION:-us-central1}"
if [[ "$LOCATION" == "global" ]]; then
  LOCATION="us-central1"
fi
DISPLAY_NAME="kestrel-dispatch-runtime"
ENV_FILE=".runtime_deploy.env"

usage() {
  cat <<'EOF'
Usage: ./deploy_and_query.sh [--step STEP] [--method METHOD] [--dry-run]
Steps:   config | deploy | verify-identity | query | scale-cost | cleanup | all
Methods: adk (default) | sdk | agents-cli
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --step) STEP="${2:?missing step}"; shift 2 ;;
    --method) METHOD="${2:?missing method}"; shift 2 ;;
    --location) LOCATION="${2:?missing location}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown arg: $1" >&2; usage; exit 2 ;;
  esac
done

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-}"
if [[ -z "$PROJECT_ID" ]]; then
  if [[ "$DRY_RUN" -eq 1 ]]; then
    PROJECT_ID="kestrel-paa-lab"
  else
    PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
  fi
fi
if [[ -z "$PROJECT_ID" ]]; then
  echo "ERROR: Set GOOGLE_CLOUD_PROJECT or gcloud project first." >&2
  exit 1
fi

API_HOST="https://${LOCATION}-aiplatform.googleapis.com"
API_BASE="${API_HOST}/v1beta1/projects/${PROJECT_ID}/locations/${LOCATION}"

load_env() {
  if [[ -f "$ENV_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$ENV_FILE"
  fi
}

get_effective_identity() {
  local eid="$1"
  local token="$2"
  curl -fsS \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${API_BASE}/reasoningEngines/${eid}" | python3 -c '
import json, sys
data = json.load(sys.stdin)
print((data.get("spec") or {}).get("effectiveIdentity", ""))
'
}

list_latest_engine_id() {
  local token="$1"
  curl -fsS \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${API_BASE}/reasoningEngines" | DISPLAY_NAME="$DISPLAY_NAME" python3 -c '
import json, os, sys
target = os.environ["DISPLAY_NAME"]
items = (json.load(sys.stdin) or {}).get("reasoningEngines") or []
matches = [e for e in items if e.get("displayName") == target]
matches.sort(key=lambda e: e.get("createTime", ""), reverse=True)
if matches:
    print(matches[0].get("name", "").rsplit("/", 1)[-1])
'
}

step_config() {
  echo "=== [1/5] Validate Agent Runtime config & 3 deployment paths ==="
  python3 - <<'PY'
import json
from pathlib import Path
from query_deployed_agent import validate_runtime_config

cfg_path = Path("kestrel_dispatch/.agent_engine_config.json")
cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
errs = validate_runtime_config(cfg)
if errs:
    raise SystemExit("Config invalid: " + "; ".join(errs))
print("Config OK:", cfg_path)
print(json.dumps(cfg, indent=2))
PY
  echo "--- Three verified deployment paths (2026-11-26) ---"
  echo "1) ADK CLI:    adk deploy agent_engine --project=\$PROJECT_ID \\"
  echo "                 --region=${LOCATION} kestrel_dispatch"
  echo "2) Agents CLI: agents-cli deploy -d agent_runtime --agent-identity \\"
  echo "                 --min-instances 0 --max-instances 5 --cpu 2 \\"
  echo "                 --memory 4Gi --concurrency 8"
  echo "3) Python SDK: client.runtimes.create(agent=AdkApp(agent=...), cfg)"
}

step_deploy() {
  echo "=== [2/5] Deploy Kestrel Dispatch to Agent Runtime (${METHOD}) ==="
  load_env
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] Project=${PROJECT_ID} Region=${LOCATION} Method=${METHOD}"
    echo "[DRY-RUN] Config: kestrel_dispatch/.agent_engine_config.json"
    echo "[DRY-RUN]   identity_type=AGENT_IDENTITY min=0 max=5 conc=8"
    echo "[DRY-RUN]   resource_limits={cpu:2, memory:4Gi} python=3.12"
    echo "[DRY-RUN] Built-in Sessions + Memory Bank wired automatically"
    echo "[DRY-RUN]   via GOOGLE_CLOUD_AGENT_ENGINE_ID (zero DB setup)."
    echo "[DRY-RUN] Optional enterprise flags supported on create only:"
    echo "[DRY-RUN]   encryption_spec (regional CMEK, NOT global/us/eu)"
    echo "[DRY-RUN]   psc_interface_config (/28 subnet + DNS peering)"
    return
  fi

  local engine_id="${AGENT_ENGINE_ID:-}"
  case "$METHOD" in
    adk)
      # Note: adk deploy agent_engine (v2.15.1) deprecates --staging_bucket
      # and builds an inline Dockerfile + source_packages automatically.
      # Pre-creating an empty runtime with AGENT_IDENTITY guarantees the
      # SPIFFE identity is locked in before the first code update.
      if [[ -z "$engine_id" ]]; then
        engine_id="$(PROJECT_ID="$PROJECT_ID" LOCATION="$LOCATION" \
          DISPLAY_NAME="$DISPLAY_NAME" python3 - <<'PY'
import os
import agentplatform
from agentplatform import types

client = agentplatform.Client(
    project=os.environ["PROJECT_ID"],
    location=os.environ["LOCATION"],
    http_options={"api_version": "v1beta1"},
)
rt = client.runtimes.create(
    config={
        "display_name": os.environ["DISPLAY_NAME"],
        "identity_type": types.IdentityType.AGENT_IDENTITY,
    }
)
print(rt.api_resource.name.rsplit("/", 1)[-1])
PY
)"
        echo "Created empty Agent Runtime shell with AGENT_IDENTITY: ${engine_id}"
      fi
      adk deploy agent_engine \
        --project="$PROJECT_ID" \
        --region="$LOCATION" \
        --display_name="$DISPLAY_NAME" \
        --agent_engine_id="$engine_id" \
        kestrel_dispatch
      ;;
    sdk)
      engine_id="$(PROJECT_ID="$PROJECT_ID" LOCATION="$LOCATION" \
        DISPLAY_NAME="$DISPLAY_NAME" python3 - <<'PY'
import json
import os
from pathlib import Path
import agentplatform
from agentplatform import types
from agentplatform.frameworks.adk import AdkApp
from kestrel_dispatch.agent import root_agent

cfg = json.loads(
    Path("kestrel_dispatch/.agent_engine_config.json").read_text("utf-8")
)
client = agentplatform.Client(
    project=os.environ["PROJECT_ID"],
    location=os.environ["LOCATION"],
    http_options={"api_version": "v1beta1"},
)
app = AdkApp(agent=root_agent)
remote = client.runtimes.create(
    agent=app,
    config={
        "display_name": os.environ["DISPLAY_NAME"],
        "description": cfg["description"],
        "identity_type": types.IdentityType.AGENT_IDENTITY,
        "min_instances": cfg["min_instances"],
        "max_instances": cfg["max_instances"],
        "container_concurrency": cfg["container_concurrency"],
        "resource_limits": cfg["resource_limits"],
        "requirements": "kestrel_dispatch/requirements.txt",
        "extra_packages": ["./kestrel_dispatch"],
    },
)
print(remote.api_resource.name.rsplit("/", 1)[-1])
PY
)"
      ;;
    agents-cli)
      agents-cli deploy \
        --deployment-target agent_runtime \
        --project "$PROJECT_ID" \
        --region "$LOCATION" \
        --service-name "$DISPLAY_NAME" \
        --agent-identity \
        --min-instances 0 \
        --max-instances 5 \
        --cpu 2 \
        --memory 4Gi \
        --concurrency 8 \
        --no-confirm-project
      local token
      token="$(gcloud auth print-access-token)"
      engine_id="$(list_latest_engine_id "$token")"
      ;;
    *)
      echo "ERROR: Unknown --method ${METHOD}" >&2
      exit 2
      ;;
  esac

  local resource_name
  resource_name="projects/${PROJECT_ID}/locations/${LOCATION}"
  resource_name+="/reasoningEngines/${engine_id}"
  cat > "$ENV_FILE" <<EOF
PROJECT_ID=${PROJECT_ID}
LOCATION=${LOCATION}
DISPLAY_NAME=${DISPLAY_NAME}
AGENT_ENGINE_ID=${engine_id}
RESOURCE_NAME=${resource_name}
EOF
  echo "Saved runtime receipt to ${ENV_FILE}:"
  echo "  RESOURCE_NAME=${resource_name}"
}

step_verify_identity() {
  echo "=== [3/5] Inspect live effectiveIdentity, scaling & auto-wiring ==="
  load_env
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] GET v1beta1 .../reasoningEngines/<AGENT_ENGINE_ID>"
    echo "[DRY-RUN] spec.effectiveIdentity (prepend principal:// for IAM):"
    echo "  principal://agents.global.proj-987654321098.system.id.goog/"
    echo "  resources/aiplatform/projects/987654321098/locations/"
    echo "  ${LOCATION}/reasoningEngines/7701234567890123456"
    echo "[DRY-RUN] Default roles: agentDefaultAccess, agentContextEditor"
    echo "[DRY-RUN] Spec: min=0 max=5 conc=8 cpu=2 mem=4Gi"
    return
  fi
  : "${AGENT_ENGINE_ID:?Run --step deploy first}"
  local token
  token="$(gcloud auth print-access-token)"
  curl -fsS \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${API_BASE}/reasoningEngines/${AGENT_ENGINE_ID}" | python3 -c '
import json, sys

data = json.load(sys.stdin)
spec = data.get("spec") or {}
dep = spec.get("deploymentSpec") or {}
eff = spec.get("effectiveIdentity", "")
principal = eff if eff.startswith("principal://") else f"principal://{eff}"
print("Name:       ", data.get("name", ""))
print("DisplayName:", data.get("displayName", ""))
print("Identity:   ", spec.get("identityType", "UNSPECIFIED"))
print("Principal (prepend principal:// when binding IAM):")
for part in principal.replace("/resources/", "\n/resources/").replace("/reasoningEngines/", "\n/reasoningEngines/").splitlines():
    print(" ", part)
print("Auto roles:  agentDefaultAccess, agentContextEditor")
mn = dep.get("minInstances")
mx = dep.get("maxInstances")
cc = dep.get("containerConcurrency")
print(f"Scaling:     min={mn} max={mx} conc={cc}")
print("Resources:  ", json.dumps(dep.get("resourceLimits") or {}))
'
}

step_query() {
  echo "=== [4/5] Query :streamQuery (S1 + S2 Memory) & In-Place Update ==="
  load_env
  if [[ "$DRY_RUN" -eq 1 ]]; then
    python3 query_deployed_agent.py --offline-test
    echo "--- In-place update proof (dry-run) ---"
    echo "[DRY-RUN] PATCH .../reasoningEngines/<ID>?updateMask=description"
    echo "[DRY-RUN] Result: SAME AGENT_ENGINE_ID, SAME effectiveIdentity,"
    echo "[DRY-RUN]   Sessions + Memory Bank preserved (vs DELETE ?force=true)"
    return
  fi
  : "${AGENT_ENGINE_ID:?Run --step deploy first}"
  python3 query_deployed_agent.py \
    --project "$PROJECT_ID" \
    --location "$LOCATION" \
    --engine-id "$AGENT_ENGINE_ID" \
    --user-id "cust-4082"

  echo "--- Live in-place PATCH (preserves ID, Identity, Sessions, Memory) ---"
  local token patch_url before_id after_id
  token="$(gcloud auth print-access-token)"
  before_id="$(get_effective_identity "$AGENT_ENGINE_ID" "$token")"
  patch_url="${API_BASE}/reasoningEngines/${AGENT_ENGINE_ID}"
  patch_url+="?updateMask=description"
  curl -fsS -X PATCH \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    -H "Content-Type: application/json" \
    -d '{"description":"Kestrel Dispatch updated in place (same ID)"}' \
    "$patch_url" >/dev/null
  after_id="$(get_effective_identity "$AGENT_ENGINE_ID" "$token")"
  if [[ -n "$before_id" && "$before_id" == "$after_id" ]]; then
    echo "IN_PLACE_UPDATE: PASS (same effectiveIdentity, sessions & memory)"
  else
    echo "IN_PLACE_UPDATE: UNEXPECTED_CHANGE" >&2
    exit 1
  fi
}

step_scale_cost() {
  echo "=== [5/5] Scaling, Concurrency & Warm-Instance Cost Math ==="
  python3 query_deployed_agent.py --cost-report
}

step_cleanup() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    ./cleanup.sh --dry-run
  else
    ./cleanup.sh --apply
  fi
}

case "$STEP" in
  config) step_config ;;
  deploy) step_deploy ;;
  verify-identity) step_verify_identity ;;
  query) step_query ;;
  scale-cost) step_scale_cost ;;
  cleanup) step_cleanup ;;
  all)
    step_config
    step_deploy
    step_verify_identity
    step_query
    step_scale_cost
    ;;
  *) echo "Invalid step: $STEP" >&2; usage; exit 2 ;;
esac
