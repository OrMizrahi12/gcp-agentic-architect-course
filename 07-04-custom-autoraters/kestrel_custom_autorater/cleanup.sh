#!/usr/bin/env bash
# Clean local cache artifacts for Lesson 7.4 (Custom autoraters).
# Ongoing idle cloud cost: $0.00/hr (local lab + pay-per-token eval calls).
set -euo pipefail

DRY_RUN=false
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=true
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGETS=(
  "${SCRIPT_DIR}/__pycache__"
  "${SCRIPT_DIR}/.pytest_cache"
)

echo "=== Lesson 7.4 Cleanup (Kestrel Custom Autorater Lab) ==="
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
  else
    echo "Already clean : $(basename "${target}")"
  fi
done

echo "Cloud resources created : 0"
echo "Ongoing idle cloud cost : \$0.00/hr"
