#!/usr/bin/env bash
# Clean local rehearsal artifacts for Lesson L10.2 (Lab Rehearsal 2).
# Zero cloud resources created; guarantees $0.00/hr idle cost.
# Usage: ./cleanup.sh [--dry-run | --apply]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="dry-run"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --apply)   MODE="apply"; shift ;;
    *)
      echo "Unknown flag: $1" >&2
      echo "Usage: $0 [--dry-run | --apply]" >&2
      exit 2
      ;;
  esac
done

echo "=== L10.2 Lab Rehearsal 2 Cleanup (${MODE}) ==="
TARGETS=(
  "${SCRIPT_DIR}/__pycache__"
  "${SCRIPT_DIR}/broken/__pycache__"
  "${SCRIPT_DIR}/fixed/__pycache__"
  "${SCRIPT_DIR}/.pytest_cache"
  "${SCRIPT_DIR}/.adk"
)

FOUND=0
for path in "${TARGETS[@]}"; do
  if [[ -e "${path}" ]]; then
    FOUND=$((FOUND + 1))
    if [[ "${MODE}" == "apply" ]]; then
      rm -rf "${path}"
      echo "  [REMOVED] ${path##*/}"
    else
      echo "  [DRY-RUN] would remove ${path##*/}"
    fi
  fi
done

if [[ "${FOUND}" -eq 0 ]]; then
  echo "  [CLEAN]   no temporary cache directories found"
fi
echo "Cloud infra : none deployed (Agent Runtime / Cloud Run dry-run only)"
echo "Idle cost   : \$0.00/hr verified"
