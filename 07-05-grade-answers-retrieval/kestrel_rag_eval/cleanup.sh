#!/usr/bin/env bash
# Lesson 7.5 cleanup script — local RAG evaluation lab ($0.00/hr idle).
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

MODE_LABEL="EXECUTE"
if [[ "$DRY_RUN" == true ]]; then
  MODE_LABEL="DRY-RUN"
fi

echo "Kestrel RAG Evaluation Lab Cleanup (Lesson 7.5)"
echo "--------------------------------------------------------------------"
echo "Mode                    : ${MODE_LABEL}"
echo "Cloud resources created : none (stateless offline / per-call APIs)"

for target in "${TARGETS[@]}"; do
  if [[ -e "$target" ]]; then
    if [[ "$DRY_RUN" == true ]]; then
      echo "Would remove local cache: $(basename "$target")"
    else
      python3 -c 'import shutil, sys; shutil.rmtree(sys.argv[1])' "$target"
      echo "Removed local cache     : $(basename "$target")"
    fi
  else
    echo "Already clean           : $(basename "$target")"
  fi
done

echo "Ongoing idle cloud cost : \$0.00/hr"
