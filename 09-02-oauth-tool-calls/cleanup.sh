#!/usr/bin/env bash
# Lesson 9.2 cleanup script (local mock Auth Provider lab -> $0.00/hr idle).
# Usage: ./cleanup.sh --dry-run | --apply
set -euo pipefail

MODE="${1:---dry-run}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
REGION="${REGION:-us-west1}"
if [[ "${REGION}" == "global" ]]; then
  REGION="us-west1"
fi

echo "=== Lesson 9.2 Cleanup (${MODE}) ==="
echo "Project / Region: ${PROJECT_ID} / ${REGION} (auth providers regional)"
echo "Local workbench : $(basename "${SCRIPT_DIR}")"
echo "Cloud resources : NONE created by local lab (127.0.0.1 ephemeral)"
echo "Optional GCP auth provider removal (enters 30-day soft-delete):"
echo "  gcloud agent-identity auth-providers delete NAME \\"
echo "    --location=${REGION} --project=${PROJECT_ID}"

if [[ "${MODE}" == "--apply" ]]; then
  for cache_dir in "__pycache__" ".pytest_cache"; do
    target="${SCRIPT_DIR}/${cache_dir}"
    if [[ -d "${target}" ]]; then
      find "${target}" -mindepth 1 -maxdepth 4 -delete 2>/dev/null || true
      rmdir "${target}" 2>/dev/null || true
    fi
  done
  echo "Removed local Python cache directories (if present)."
elif [[ "${MODE}" == "--dry-run" ]]; then
  echo "Dry run: would clear local __pycache__ and .pytest_cache only."
else
  echo "Usage: ./cleanup.sh --dry-run | --apply" >&2
  exit 2
fi

echo "Idle cloud cost: \$0.00/hr"
