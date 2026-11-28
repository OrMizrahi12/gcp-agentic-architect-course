#!/usr/bin/env bash
# Idempotent Agent Registry catalog workflow for Kestrel Couriers (Lesson L5.10).
# Uses the verified GA agentregistry/v1 gcloud CLI commands.
#
# Usage:
#   ./register_kestrel_catalog.sh --step all --dry-run
#   ./register_kestrel_catalog.sh --step enable
#   ./register_kestrel_catalog.sh --step register-agent
#   ./register_kestrel_catalog.sh --step register-mcp
#   ./register_kestrel_catalog.sh --step register-endpoint
#   ./register_kestrel_catalog.sh --step search
#   ./register_kestrel_catalog.sh --step update-demo
#   ./register_kestrel_catalog.sh --step cleanup

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
SPECS_DIR="specs"
ENV_OUT=".catalog_resources.env"

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
LOCATION="${AGENT_REGISTRY_LOCATION:-us-central1}"
STEP="all"
DRY_RUN=0

AGENT_SERVICE_ID="dispatch-refund-agent"
MCP_SERVICE_ID="kestrel-customs-mcp"
ENDPOINT_SERVICE_ID="kestrel-dispatch-endpoint"

CUSTOMS_MCP_URL="${CUSTOMS_MCP_URL:-https://kestrel-customs-mcp.us-central1.run.app/mcp}"
CUSTOMS_MCP_URL_V2="${CUSTOMS_MCP_URL_V2:-https://kestrel-customs-mcp-v2.us-central1.run.app/mcp}"
CARRIER_ENDPOINT_URL="${CARRIER_ENDPOINT_URL:-https://carrier-rates.example.com/v1/quotes}"

usage() {
  cat <<'EOF'
Usage: ./register_kestrel_catalog.sh [options]
  --step STEP       enable | register-agent | register-mcp |
                    register-endpoint | search | update-demo |
                    cleanup | all (default: all)
  --project ID      Google Cloud governance project (default: kestrel-paa-lab)
  --location LOC    Agent Registry location (default: us-central1)
  --dry-run         Print commands without executing them
  -h, --help        Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --step)
      STEP="${2:?missing --step value}"
      shift 2
      ;;
    --project)
      PROJECT_ID="${2:?missing --project value}"
      shift 2
      ;;
    --location)
      LOCATION="${2:?missing --location value}"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "[ERROR] Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    local line="[DRY-RUN]"
    local arg q head tail
    for arg in "$@"; do
      q="${arg}"
      if [[ "$q" == *" "* ]]; then
        q="\"${q}\""
      fi
      if (( ${#line} + 1 + ${#q} > 74 )); then
        printf '%s \\\n' "$line"
        if (( 2 + ${#q} > 76 )) && [[ "$q" == *","* ]]; then
          head="${q%%,*}"
          tail="${q#*,}"
          printf '  %s,\\\n' "$head"
          line="${tail}"
        else
          line="  ${q}"
        fi
      else
        line="${line} ${q}"
      fi
    done
    printf '%s\n' "$line"
    return 0
  fi
  "$@"
}

service_exists() {
  local svc_id="$1"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    return 1
  fi
  gcloud agent-registry services describe "$svc_id" \
    --project="$PROJECT_ID" \
    --location="$LOCATION" \
    --format="value(name)" >/dev/null 2>&1
}

step_enable() {
  echo "=== [1/5] Enable Agent Registry API (v1, GA) ==="
  run_cmd gcloud services enable agentregistry.googleapis.com \
    --project="$PROJECT_ID"
}

step_register_agent() {
  echo "=== [2/5] Register A2A Agent: ${AGENT_SERVICE_ID} ==="
  local card="${SPECS_DIR}/dispatch-refund-agent-card.json"
  if [[ ! -f "$card" ]]; then
    echo "[ERROR] Missing Agent Card: $card" >&2
    exit 1
  fi
  if service_exists "$AGENT_SERVICE_ID"; then
    echo "[SKIP] Service ${AGENT_SERVICE_ID} already registered."
    return 0
  fi
  # For --agent-spec-type=a2a-agent-card, --interfaces MUST be omitted:
  # Agent Registry reads supportedInterfaces from the A2A Agent Card JSON.
  run_cmd gcloud agent-registry services create "$AGENT_SERVICE_ID" \
    --project="$PROJECT_ID" \
    --location="$LOCATION" \
    --display-name="Kestrel Dispatch Refund Agent" \
    --description="A2A specialist for delay refunds and carrier credits." \
    --agent-spec-type=a2a-agent-card \
    --agent-spec-content="$card"
}

step_register_mcp() {
  echo "=== [3/5] Register MCP Server: ${MCP_SERVICE_ID} ==="
  local spec="${SPECS_DIR}/kestrel-customs-toolspec.json"
  if [[ ! -f "$spec" ]]; then
    echo "[ERROR] Missing MCP tool spec: $spec" >&2
    exit 1
  fi
  if service_exists "$MCP_SERVICE_ID"; then
    echo "[SKIP] Service ${MCP_SERVICE_ID} already registered."
    return 0
  fi
  run_cmd gcloud agent-registry services create "$MCP_SERVICE_ID" \
    --project="$PROJECT_ID" \
    --location="$LOCATION" \
    --display-name="Kestrel Customs MCP Server" \
    --description="Cloud Run MCP tools for customs, reroutes, and refunds." \
    --mcp-server-spec-type=tool-spec \
    --mcp-server-spec-content="$spec" \
    --interfaces="url=${CUSTOMS_MCP_URL},protocolBinding=jsonrpc"
}

step_register_endpoint() {
  echo "=== [4/5] Register External Endpoint: ${ENDPOINT_SERVICE_ID} ==="
  if service_exists "$ENDPOINT_SERVICE_ID"; then
    echo "[SKIP] Service ${ENDPOINT_SERVICE_ID} already registered."
    return 0
  fi
  run_cmd gcloud agent-registry services create "$ENDPOINT_SERVICE_ID" \
    --project="$PROJECT_ID" \
    --location="$LOCATION" \
    --display-name="Kestrel Carrier Rates Endpoint" \
    --description="External carrier REST quotes API governed on egress." \
    --endpoint-spec-type=no-spec \
    --interfaces="url=${CARRIER_ENDPOINT_URL},protocolBinding=http-json"
}

step_search() {
  echo "=== [5/5] Search & Filter Kestrel Catalog (${LOCATION} + global) ==="
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "--- Writable Services -> Projected Read-Only Resource Names ---"
    for sid in "$AGENT_SERVICE_ID" "$MCP_SERVICE_ID" "$ENDPOINT_SERVICE_ID"; do
      run_cmd gcloud agent-registry services describe "$sid" \
        --project="$PROJECT_ID" \
        --location="$LOCATION" \
        --format="value(name,registryResource)"
    done
  else
    local agent_res mcp_res ep_res proj_prefix
    agent_res="$(gcloud agent-registry services describe "$AGENT_SERVICE_ID" \
      --project="$PROJECT_ID" --location="$LOCATION" \
      --format='value(registryResource)')"
    mcp_res="$(gcloud agent-registry services describe "$MCP_SERVICE_ID" \
      --project="$PROJECT_ID" --location="$LOCATION" \
      --format='value(registryResource)')"
    ep_res="$(gcloud agent-registry services describe "$ENDPOINT_SERVICE_ID" \
      --project="$PROJECT_ID" --location="$LOCATION" \
      --format='value(registryResource)')"
    cat > "$ENV_OUT" <<EOF
export GOOGLE_CLOUD_PROJECT="${PROJECT_ID}"
export AGENT_REGISTRY_LOCATION="${LOCATION}"
export KESTREL_REFUND_AGENT_RESOURCE="${agent_res}"
export KESTREL_CUSTOMS_MCP_RESOURCE="${mcp_res}"
export KESTREL_CARRIER_ENDPOINT_RESOURCE="${ep_res}"
EOF
    proj_prefix="${agent_res%/agents/*}"
    echo "--- Projected Read-Only Resources (${proj_prefix}) ---"
    echo "  agent    : ${agent_res#${proj_prefix}/}"
    echo "  mcp      : ${mcp_res#${proj_prefix}/}"
    echo "  endpoint : ${ep_res#${proj_prefix}/}"
    echo "  saved    : ${ENV_OUT}"

    # Wait briefly for async search index propagation after services create
    local _attempt
    for _attempt in 1 2 3 4 5 6; do
      if gcloud agent-registry mcp-servers search \
          --project="$PROJECT_ID" --location="$LOCATION" \
          --search-string="customs" \
          --flatten="mcpServers[]" \
          --format="value(mcpServers.displayName)" 2>/dev/null | grep -q "Kestrel"; then
        break
      fi
      sleep 2
    done
  fi

  echo "--- Search A2A Agents (skills.tags:refunds) ---"
  run_cmd gcloud agent-registry agents search \
    --project="$PROJECT_ID" \
    --location="$LOCATION" \
    --search-string="skills.tags:refunds" \
    --flatten="agents[]" \
    --format="table(agents.displayName:label=AGENT,agents.name.basename():label=RESOURCE_ID)"

  echo "--- Search Regional MCP Servers (customs) ---"
  run_cmd gcloud agent-registry mcp-servers search \
    --project="$PROJECT_ID" \
    --location="$LOCATION" \
    --search-string="customs" \
    --flatten="mcpServers[]" \
    --format="table(mcpServers.displayName:label=MCP_SERVER,mcpServers.name.basename():label=RESOURCE_ID)"

  echo "--- Auto-Registered Google Cloud MCP Servers (location=global) ---"
  run_cmd gcloud agent-registry mcp-servers list \
    --project="$PROJECT_ID" \
    --location=global \
    --limit=5 \
    --format="table(displayName:label=GOOGLE_CLOUD_MCP,name.basename():label=GLOBAL_RESOURCE_ID)"

  if [[ "$DRY_RUN" -eq 0 ]]; then
    local bq_urn
    bq_urn="$(gcloud agent-registry mcp-servers list \
      --project="$PROJECT_ID" --location=global \
      --filter="displayName='bigquery.googleapis.com'" \
      --format="value(mcpServerId)" 2>/dev/null || true)"
    if [[ -n "$bq_urn" ]]; then
      echo "  BigQuery global URN : ${bq_urn}"
    fi
  fi

  echo "--- Filter Endpoints (endpoints support list --filter, not search) ---"
  run_cmd gcloud agent-registry endpoints list \
    --project="$PROJECT_ID" \
    --location="$LOCATION" \
    --filter="displayName='Kestrel Carrier Rates Endpoint'" \
    --format="table(displayName:label=ENDPOINT,name.basename():label=RESOURCE_ID)"
}

step_update_demo() {
  echo "=== Live Endpoint Migration via Service Update (Zero Agent Edits) ==="
  run_cmd gcloud agent-registry services update "$MCP_SERVICE_ID" \
    --project="$PROJECT_ID" \
    --location="$LOCATION" \
    --interfaces="url=${CUSTOMS_MCP_URL_V2},protocolBinding=jsonrpc" \
    --format="table(name.basename():label=SERVICE,interfaces[0].url:label=UPDATED_URL,interfaces[0].protocolBinding:label=BINDING)"
}

step_cleanup() {
  echo "=== Cleanup Kestrel Agent Registry Entries ==="
  if [[ "$DRY_RUN" -eq 1 ]]; then
    ./cleanup.sh --project "$PROJECT_ID" --location "$LOCATION" --dry-run
  else
    ./cleanup.sh --project "$PROJECT_ID" --location "$LOCATION" --apply
  fi
}

case "$STEP" in
  enable)            step_enable ;;
  register-agent)    step_register_agent ;;
  register-mcp)      step_register_mcp ;;
  register-endpoint) step_register_endpoint ;;
  search)            step_search ;;
  update-demo)       step_update_demo ;;
  cleanup)           step_cleanup ;;
  all)
    step_enable
    step_register_agent
    step_register_mcp
    step_register_endpoint
    step_search
    ;;
  *)
    echo "[ERROR] Unknown --step: $STEP" >&2
    usage >&2
    exit 2
    ;;
esac
