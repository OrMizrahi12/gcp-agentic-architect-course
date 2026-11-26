#!/usr/bin/env bash
# Clean up local CI evaluation artifacts (Lesson 7.6 — $0.00/hr idle cost).
set -euo pipefail

DRY_RUN=0
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REL_TARGETS=(
  "artifacts"
  ".pytest_cache"
  "__pycache__"
)

echo "=== Kestrel CI Eval Lab Cleanup ==="
for rel in "${REL_TARGETS[@]}"; do
  target="${SCRIPT_DIR}/${rel}"
  if [[ -e "${target}" ]]; then
    if [[ "${DRY_RUN}" -eq 1 ]]; then
      echo "[dry-run] would remove: ${rel}"
    else
      rm -rf "${target}"
      echo "[removed] ${rel}"
    fi
  else
    echo "[clean]   not present : ${rel}"
  fi
done

echo "Optional cloud teardown (only if you created triggers/WIF/buckets):"
echo "  gcloud builds triggers delete kestrel-pr-eval --region=global"
echo "  gcloud storage rm -r gs://\${PROJECT_ID}-kestrel-eval-reports"
echo "Ongoing idle cloud cost : \$0.00/hr"
