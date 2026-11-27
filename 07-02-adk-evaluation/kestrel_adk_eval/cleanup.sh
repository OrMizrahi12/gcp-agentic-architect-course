#!/usr/bin/env bash
# Cleanup script for Lesson 7.2 (ADK evaluation local lab)
# Removes local ADK eval caches and pytest artifacts. Cloud cost: $0.00/hr.
set -euo pipefail

DRY_RUN=false
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=true
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGETS=(
  "${SCRIPT_DIR}/.adk"
  "${SCRIPT_DIR}/kestrel_dispatch/.adk"
  "${SCRIPT_DIR}/.pytest_cache"
  "${SCRIPT_DIR}/__pycache__"
  "${SCRIPT_DIR}/kestrel_dispatch/__pycache__"
  "${SCRIPT_DIR}/tests/__pycache__"
)

echo "=== Lesson 7.2 Cleanup (ADK Evaluation Local Lab) ==="
for target in "${TARGETS[@]}"; do
  if [[ -e "${target}" ]]; then
    if [[ "${DRY_RUN}" == "true" ]]; then
      echo "[dry-run] Would trash: ${target}"
    else
      if command -v gio >/dev/null 2>&1; then
        gio trash "${target}"
      else
        rm -r "${target}"
      fi
      echo "[cleaned] ${target}"
    fi
  fi
done

echo "Cloud resources created : 0"
echo "Ongoing idle cloud cost : \$0.00/hr"
