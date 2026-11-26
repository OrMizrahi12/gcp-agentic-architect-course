#!/usr/bin/env bash
# Lesson 6.6 local cleanup script (zero cloud resources created).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:---dry-run}"

case "${MODE}" in
  --dry-run|--apply)
    ;;
  *)
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
    ;;
esac

echo "=== Lesson 6.6 Cleanup (Local ADK 2.15.1 Graph Lab) ==="
echo "Mode           : ${MODE}"
echo "Lab directory  : ${SCRIPT_DIR}"
echo "Cloud resources: None created (100% local ADK 2.15.1 lab)"

TARGETS=(
  "${SCRIPT_DIR}/.adk"
  "${SCRIPT_DIR}/__pycache__"
  "${SCRIPT_DIR}/kestrel_graph/__pycache__"
)

for target in "${TARGETS[@]}"; do
  if [[ -e "${target}" ]]; then
    if [[ "${MODE}" == "--dry-run" ]]; then
      echo "Would remove   : ${target}"
    else
      rm -rf "${target}"
      echo "Removed        : ${target}"
    fi
  fi
done

echo "Idle cloud cost: \$0.00/hr"
