#!/usr/bin/env bash
# Cleanup script for Lesson L5.10 (Agent Registry: one catalog for agents and tools).
# Deletes all three manually registered Kestrel Service resources, which also
# removes their projected read-only Agent, McpServer, and Endpoint entries.
#
# Cost note (verified 2026-11-26):
#   Agent Registry baseline storage, registration, and search are $0.00 Always.
#   Cleanup removes all test catalog entries cleanly back to $0.00/hr.
#
# Usage:
#   ./cleanup.sh --dry-run
#   ./cleanup.sh --apply

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
LOCATION="${AGENT_REGISTRY_LOCATION:-us-central1}"
MODE="dry-run"

SERVICES=(
  "dispatch-refund-agent"
  "kestrel-customs-mcp"
  "kestrel-dispatch-endpoint"
)

usage() {
  cat <<'EOF'
Usage: ./cleanup.sh [--dry-run | --apply] [--project ID] [--location LOC]
  --dry-run       Show delete commands without executing (default)
  --apply         Delete all Kestrel Agent Registry Service resources
  --project ID    Governance project ID (default: kestrel-paa-lab)
  --location LOC  Agent Registry location (default: us-central1)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      MODE="dry-run"
      shift
      ;;
    --apply)
      MODE="apply"
      shift
      ;;
    --project)
      PROJECT_ID="${2:?missing --project value}"
      shift 2
      ;;
    --location)
      LOCATION="${2:?missing --location value}"
      shift 2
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

echo "=== L5.10 Cleanup (${MODE}) :: ${PROJECT_ID} / ${LOCATION} ==="

for svc_id in "${SERVICES[@]}"; do
  cmd=(
    gcloud agent-registry services delete "$svc_id"
    --project="$PROJECT_ID"
    --location="$LOCATION"
    --quiet
  )
  if [[ "$MODE" == "dry-run" ]]; then
    printf '[DRY-RUN] gcloud agent-registry services delete %s \\\n' "$svc_id"
    printf '  --project=%s --location=%s --quiet\n' "$PROJECT_ID" "$LOCATION"
  else
    if gcloud agent-registry services describe "$svc_id" \
        --project="$PROJECT_ID" --location="$LOCATION" \
        --format="value(name)" >/dev/null 2>&1; then
      "${cmd[@]}"
      echo "[DELETED] services/${svc_id}"
    else
      echo "[ABSENT]  services/${svc_id} (already removed)"
    fi
  fi
done

if [[ "$MODE" == "apply" ]]; then
  rm -f "${SCRIPT_DIR}/.catalog_resources.env"
  rm -rf "${SCRIPT_DIR}/__pycache__" \
         "${SCRIPT_DIR}/kestrel_registry_client/__pycache__"
  echo "--- Verify remaining manual services in ${LOCATION} ---"
  gcloud agent-registry services list \
    --project="$PROJECT_ID" \
    --location="$LOCATION" \
    --format="table(name,displayName)" || true
  echo "[OK] Kestrel Agent Registry entries removed. Idle cost: \$0.00/hr."
else
  echo "[DRY-RUN] Would remove local .catalog_resources.env if present."
  echo "[DRY-RUN] Re-run with --apply to delete services cleanly."
fi
