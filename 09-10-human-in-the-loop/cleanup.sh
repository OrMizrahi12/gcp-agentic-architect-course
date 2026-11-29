#!/usr/bin/env bash
# Cleanup script for Lesson L9.10 — Human in the loop ($0.00/hr idle).
set -euo pipefail

MODE="dry-run"
if [[ "${1:-}" == "--apply" ]]; then
  MODE="apply"
elif [[ "${1:-}" == "--dry-run" || -z "${1:-}" ]]; then
  MODE="dry-run"
else
  echo "Usage: ./cleanup.sh [--dry-run | --apply]" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

SEP="======================================================================"
echo "${SEP}"
echo "Kestrel Dispatch HITL Lab Cleanup (mode: ${MODE})"
echo "${SEP}"
echo "Cloud resources created : NONE (100% local ADK 2.15.1 lab)"
echo "Idle cloud cost         : \$0.00/hr"

TARGETS=(
  "__pycache__"
  ".pytest_cache"
)

for rel in "${TARGETS[@]}"; do
  full="${SCRIPT_DIR}/${rel}"
  if [[ -d "${full}" ]]; then
    if [[ "${MODE}" == "apply" ]]; then
      find "${full}" -mindepth 1 -maxdepth 4 -delete 2>/dev/null || true
      rmdir "${full}" 2>/dev/null || true
      echo "Removed local cache     : ${rel}"
    else
      echo "[dry-run] Would remove  : ${rel}"
    fi
  else
    echo "Already clean           : ${rel}"
  fi
done

echo "Status                  : CLEAN (\$0.00/hr idle)"
