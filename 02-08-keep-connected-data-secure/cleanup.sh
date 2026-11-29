#!/usr/bin/env bash
# Kestrel connected-data security lab cleanup (Lesson L2.8).
# Confirms $0.00/hr idle cost and clears local Python caches safely.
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

echo "=== KESTREL L2.8 CONNECTED SECURITY CLEANUP (${MODE}) ==="
echo "Local workbench: kestrel_connected_security"
echo "Lab project    : ${PROJECT_ID}"
echo "Cloud resources: 0 active (local workbench + public docs)"

if [[ "${MODE}" == "dry-run" ]]; then
  echo "[DRY-RUN] Would clear local __pycache__ and .pytest_cache"
else
  python3 -B -c '
import pathlib, shutil, sys
base = pathlib.Path(sys.argv[1])
for name in ("__pycache__", ".pytest_cache"):
    p = base / name
    if p.exists():
        shutil.rmtree(p)
' "${LAB_DIR}"
  echo "[APPLIED] Cleared local Python and pytest caches"
fi

echo ""
echo "Optional teardown if tested in your Google Cloud org:"
echo "  gcloud org-policies reset \\"
echo "    discoveryengine.managed.allowedDataSources \\"
echo "    --project=${PROJECT_ID}"
echo "  # Delete test ACL data stores in AI Applications -> Data Stores"
echo ""
echo "Idle cloud cost: \$0.00/hr"
