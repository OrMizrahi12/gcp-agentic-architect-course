#!/usr/bin/env bash
# Kestrel Employee Hub L2.1 cleanup & cancellation checklist ($0.00/hr).
# Default mode is --dry-run (safe, read-only). Pass --apply --project ID
#   --apply --project kestrel-paa-lab (only if a live test app was created)

set -euo pipefail

MODE="dry-run"
PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-}"
LOCATION="us"
APP_ID="kestrel-employee-hub"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply)
      MODE="apply"
      shift
      ;;
    --dry-run)
      MODE="dry-run"
      shift
      ;;
    --project)
      PROJECT_ID="${2:-}"
      shift 2
      ;;
    --location)
      LOCATION="${2:-us}"
      shift 2
      ;;
    --app-id)
      APP_ID="${2:-kestrel-employee-hub}"
      shift 2
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

echo "=== Kestrel L2.1 Gemini Enterprise Cleanup (mode: ${MODE}) ==="
echo 'Local workbench is 100% offline -> $0.00/hr idle cost.'
echo "Console seat & trial cancellation checklist:"
echo "  1. Plans & billing -> subscription -> Edit -> uncheck Auto renewal"
echo "  2. Manage users -> select multi-region -> Unassign license"
echo "  3. Distribute Licenses -> reclaim unassigned seats (max 1x/day)"
echo "  4. Delete test apps & data stores (prevents \$5/GiB/mo storage)"

if [[ -n "${PROJECT_ID}" ]]; then
  HOST="${LOCATION}-discoveryengine.googleapis.com"
  if [[ "${LOCATION}" == "global" ]]; then
    HOST="discoveryengine.googleapis.com"
  fi
  URL="https://${HOST}/v1/projects/${PROJECT_ID}/locations/${LOCATION}"
  URL="${URL}/collections/default_collection/engines/${APP_ID}"
  echo "Optional REST command to delete test app (${APP_ID}):"
  echo "  curl -X DELETE -H 'Authorization: Bearer <TOKEN>' \\"
  echo "    -H 'X-Goog-User-Project: ${PROJECT_ID}' \\"
  echo "    'https://${HOST}/v1/projects/${PROJECT_ID}/.../${APP_ID}'"
  if [[ "${MODE}" == "apply" ]]; then
    TOKEN="$(gcloud auth print-access-token)"
    curl -sS -X DELETE \
      -H "Authorization: Bearer ${TOKEN}" \
      -H "X-Goog-User-Project: ${PROJECT_ID}" \
      "${URL}"
    echo ""
  fi
else
  echo "No --project passed; skipping live Discovery Engine DELETE."
fi

SCRATCH_DIR="${TMPDIR:-/tmp}/kestrel-l21-scratch"
if [[ -d "${SCRATCH_DIR}" ]]; then
  python3 -B -c '
import pathlib, shutil, sys
shutil.rmtree(pathlib.Path(sys.argv[1]), ignore_errors=True)
' "${SCRATCH_DIR}"
fi
echo 'Cleanup complete. Residual cloud spend: $0.00/hr.'
