#!/usr/bin/env bash
set -euo pipefail

DRY_RUN=0
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRATCH_DIR="/tmp/kestrel-l410-cli-demo"

echo "=== Kestrel L4.10 Cleanup (dry_run=${DRY_RUN}) ==="
TARGETS=(
  "${SCRIPT_DIR}/demo-results.json"
  "${SCRIPT_DIR}/__pycache__"
  "${SCRIPT_DIR}/kestrel_skill_agent/__pycache__"
  "${SCRATCH_DIR}"
)

for target in "${TARGETS[@]}"; do
  if [[ -e "${target}" ]]; then
    if [[ "${DRY_RUN}" -eq 1 ]]; then
      echo "[DRY-RUN] Would remove: ${target}"
    else
      rm -rf "${target}"
      echo "[CLEANED] Removed: ${target}"
    fi
  else
    echo "[SKIP] Not present: ${target}"
  fi
done

echo ""
echo "Optional cloud cleanup (ONLY if you deployed to Agent Runtime):"
echo "  gcloud ai reasoning-engines list --region=us-central1"
echo "  gcloud ai reasoning-engines delete <ID> --region=us-central1"
echo ""
echo "Zero cloud services provisioned by this local lab."
echo "Post-cleanup idle cost: \$0.00/hr"
