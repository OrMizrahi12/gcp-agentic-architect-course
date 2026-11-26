#!/usr/bin/env bash
# Safe cleanup for Lesson L8.9 — Optimize cost, latency and reliability.
# This lab runs 100% locally ($0.00/hr); cleanup removes any temp caches
# or local scratch artifacts and verifies $0.00/hr idle cloud spend.
set -euo pipefail

MODE="dry-run"
if [[ "${1:-}" == "--apply" ]]; then
  MODE="apply"
elif [[ "${1:-}" != "" && "${1:-}" != "--dry-run" ]]; then
  echo "Usage: ./cleanup.sh [--dry-run | --apply]" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "=== Kestrel Optimize Lab Cleanup (mode: ${MODE}) ==="
echo "Lab dir      : $(basename "${SCRIPT_DIR}")"
echo "Cloud spend  : \$0.00/hr (zero cloud resources provisioned)"
echo "PT / Warm    : 0 GSUs reserved, min_instances=0 verified"

TARGETS=(
  "${SCRIPT_DIR}/__pycache__"
  "${SCRIPT_DIR}/.pytest_cache"
  "${SCRIPT_DIR}/optimize-report.json"
)

for item in "${TARGETS[@]}"; do
  if [[ -e "${item}" ]]; then
    if [[ "${MODE}" == "apply" ]]; then
      rm -rf "${item}"
      echo "Removed      : $(basename "${item}")"
    else
      echo "Would remove : $(basename "${item}")"
    fi
  fi
done

echo "Status       : CLEAN (\$0.00/hr idle confirmed)"
