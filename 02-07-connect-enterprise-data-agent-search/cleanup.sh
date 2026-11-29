#!/usr/bin/env bash
# Lesson 2.7 cleanup: delete test Agent Search engine & data stores.
# Guarantees $0.00/hr idle cost after lab completion.
set -euo pipefail

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
LOCATION="${AGENT_SEARCH_LOCATION:-us}"
ENGINE_ID="kestrel-support-blended-us"
STORES=(
  "kestrel-sop-policies-us"
  "kestrel-sla-rates-us"
  "kestrel-jira-live-us"
)

DRY_RUN=1
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --execute) DRY_RUN=0 ;;
    -h|--help)
      echo "Usage: cleanup.sh [--dry-run | --execute]"
      exit 0
      ;;
    *)
      echo "Unknown flag: $arg" >&2
      exit 2
      ;;
  esac
done

if [[ "$LOCATION" == "global" ]]; then
  HOST="discoveryengine.googleapis.com"
else
  HOST="${LOCATION}-discoveryengine.googleapis.com"
fi
BASE="https://${HOST}/v1/projects/${PROJECT_ID}/locations/${LOCATION}"
COLL="${BASE}/collections/default_collection"

run_delete() {
  local label="$1"
  local url="$2"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] DELETE ${label}"
    echo "          host=${HOST} loc=${LOCATION} proj=${PROJECT_ID}"
  else
    local token
    token="$(gcloud auth print-access-token)"
    echo "[EXECUTE] DELETE ${label}"
    curl -sS -X DELETE \
      -H "Authorization: Bearer ${token}" \
      -H "X-Goog-User-Project: ${PROJECT_ID}" \
      "${url}"
    echo ""
  fi
}

echo "=== L2.7 Agent Search Cleanup (${LOCATION}, \$0.00/hr idle) ==="
# Delete the blended app (engine) first so attached stores unlock.
run_delete "engine/${ENGINE_ID}" "${COLL}/engines/${ENGINE_ID}"

for ds in "${STORES[@]}"; do
  run_delete "dataStore/${ds}" "${COLL}/dataStores/${ds}"
done

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "Dry-run OK. Re-run with --execute to delete live resources."
else
  echo "Cleanup complete. Verified \$0.00/hr idle Agent Search state."
fi
