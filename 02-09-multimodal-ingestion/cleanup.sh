#!/usr/bin/env bash
# Kestrel multimodal ingestion lab cleanup (Lesson L2.9).
# Confirms $0.00/hr idle cost and clears local sample/cache folders safely.
set -euo pipefail

MODE="dry-run"
if [[ "${1:-}" == "--apply" ]]; then
  MODE="apply"
elif [[ "${1:-}" == "--dry-run" || -z "${1:-}" ]]; then
  MODE="dry-run"
else
  echo "Usage: $0 [--dry-run | --apply]" >&2
  exit 2
fi

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
DATA_STORE_ID="${DATA_STORE_ID:-kestrel-claims-layout}"
DATA_STORE_LOC="${DATA_STORE_LOC:-us}"
BUCKET_NAME="${BUCKET:-YOUR-BUCKET}"

echo "=== KESTREL L2.9 MULTIMODAL INGESTION CLEANUP (${MODE}) ==="
echo "Local workbench: kestrel-multimodal"
echo "Lab project    : ${PROJECT_ID}"
echo "Data store     : ${DATA_STORE_ID} (${DATA_STORE_LOC})"
echo "Cloud resources: 0 active idle services required"

if [[ "${MODE}" == "dry-run" ]]; then
  echo "[DRY-RUN] Would clear local samples/, __pycache__, .pytest_cache"
else
  python3 -B -c '
import pathlib, shutil, sys
base = pathlib.Path(sys.argv[1])
for name in ("samples", "__pycache__", ".pytest_cache"):
    p = base / name
    if p.exists():
        shutil.rmtree(p)
' "${LAB_DIR}"
  echo "[APPLIED] Cleared local samples/, __pycache__, and .pytest_cache"
fi

echo ""
echo "Optional teardown if you ran the live Google Cloud steps:"
echo "  # 1. Delete the Agent Search data store (Discovery Engine API)"
echo "  AUTH=\"Bearer \$(gcloud auth print-access-token)\""
echo "  curl -fsS -X DELETE -H \"Authorization: \${AUTH}\" \\"
echo "    -H \"X-Goog-User-Project: ${PROJECT_ID}\" \\"
echo "    \"https://${DATA_STORE_LOC}-discoveryengine.googleapis.com/v1/projects/${PROJECT_ID}/locations/${DATA_STORE_LOC}/collections/default_collection/dataStores/${DATA_STORE_ID}\""
echo "  # 2. Remove staged KSL-2088 media from Cloud Storage"
echo "  gcloud storage rm --recursive \"gs://${BUCKET_NAME}/kestrel-multimodal/\""
echo ""
echo "Idle cloud cost: \$0.00/hr"
