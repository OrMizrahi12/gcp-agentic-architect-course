#!/usr/bin/env bash
set -euo pipefail

# Kestrel Couriers — Lesson L9.11 Cleanup Script ($0.00/hr idle)
# Removes local Python/pytest caches; prints optional GCP teardown steps.

MODE="${1:---dry-run}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
REGION="${REGION:-us-central1}"
if [[ "${REGION}" == "global" ]]; then
  REGION="us-central1"
fi

echo "=== Kestrel L9.11 Cleanup (${MODE}) ==="
echo "Workbench : $(basename "${SCRIPT_DIR}") | ${PROJECT_ID} (${REGION})"

if [[ "${MODE}" == "--apply" ]]; then
  for cache_dir in "__pycache__" ".pytest_cache"; do
    target="${SCRIPT_DIR}/${cache_dir}"
    if [[ -d "${target}" ]]; then
      find "${target}" -mindepth 1 -maxdepth 4 -delete 2>/dev/null || true
      rmdir "${target}" 2>/dev/null || true
    fi
  done
  echo "Removed local Python/pytest caches (if present)."
elif [[ "${MODE}" == "--dry-run" ]]; then
  echo "Dry-run: would clear __pycache__ and .pytest_cache if present."
else
  echo "Usage: ./cleanup.sh [--dry-run|--apply]" >&2
  exit 2
fi

cat <<EOF
Optional cloud teardown (if you created live GCP resources in your lab):
  bq query --use_legacy_sql=false \\
    'DROP ALL ROW ACCESS POLICIES ON ${PROJECT_ID}.kestrel_ops.shipments'
  gcloud agent-identity auth-providers disable kestrel-bq-3lo \\
    --location=${REGION} --project=${PROJECT_ID}
Idle cloud cost: \$0.00/hr
EOF
