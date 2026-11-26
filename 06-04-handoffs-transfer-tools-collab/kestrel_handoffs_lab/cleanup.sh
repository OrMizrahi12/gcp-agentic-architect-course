#!/usr/bin/env bash
set -euo pipefail

# Clean local ephemeral artifacts for Kestrel Handoffs Lab (L6.4).
# Zero cloud resources are created by this local ADK lab ($0.00/hr idle).

MODE="apply"
if [[ "${1:-}" == "--dry-run" ]]; then
  MODE="dry-run"
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGETS=(
  "${SCRIPT_DIR}/__pycache__"
  "${SCRIPT_DIR}/kestrel_handoffs/__pycache__"
  "${SCRIPT_DIR}/.adk"
  "${SCRIPT_DIR}/live-handoffs-trace.json"
)

echo "Kestrel Handoffs Lab cleanup (mode=${MODE})"
FOUND=0
for path in "${TARGETS[@]}"; do
  if [[ -e "${path}" ]]; then
    FOUND=1
    if [[ "${MODE}" == "dry-run" ]]; then
      echo "  [dry-run] would remove: ${path}"
    else
      rm -rf "${path}"
      echo "  removed: ${path}"
    fi
  fi
done

if [[ "${FOUND}" -eq 0 ]]; then
  echo "  nothing to remove (workspace already clean)"
fi

echo "Cloud resources created: 0"
echo "Idle cloud cost: \$0.00/hr"
