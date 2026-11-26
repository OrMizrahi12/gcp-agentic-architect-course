#!/usr/bin/env bash
# Cleanup script for Lesson 6.1 (MCP up close — 100% local wire-trace lab).
# No cloud resources are created; cleans local __pycache__ artifacts only.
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

echo "=== Lesson 6.1 Cleanup (Local Wire-Trace Lab) ==="
echo "Mode           : ${MODE}"
echo "Lab directory  : ${SCRIPT_DIR}"
echo "Cloud resources: None created (100% local 127.0.0.1 stdlib)"

if [[ "${MODE}" == "--dry-run" ]]; then
  echo "Would remove   : ${SCRIPT_DIR}/__pycache__ (if present)"
  echo "Idle cloud cost: \$0.00/hr"
  exit 0
fi

rm -rf "${SCRIPT_DIR}/__pycache__"
echo "Removed local __pycache__ artifacts."
echo "Idle cloud cost: \$0.00/hr"
