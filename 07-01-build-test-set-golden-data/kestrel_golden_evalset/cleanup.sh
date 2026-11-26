#!/usr/bin/env bash
# Clean up local generated artifacts for Lesson 7.1 ($0.00/hr cloud cost).
set -euo pipefail

MODE="${1:---dry-run}"
LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== Lesson 7.1 Clean-up ($MODE) ==="
echo "Cloud resources created : 0 (100% local ADK EvalSet lab)"
echo "Idle cloud cost         : \$0.00/hr"

TARGETS=(
  "$LAB_DIR/out"
  "$LAB_DIR/__pycache__"
)

for target in "${TARGETS[@]}"; do
  if [[ -e "$target" ]]; then
    if [[ "$MODE" == "--apply" ]]; then
      if command -v gio >/dev/null 2>&1; then
        gio trash "$target"
        echo "Trashed: ${target#$LAB_DIR/}"
      else
        rm -r "$target"
        echo "Removed: ${target#$LAB_DIR/}"
      fi
    else
      echo "Would clean: ${target#$LAB_DIR/}"
    fi
  else
    echo "Clean: ${target#$LAB_DIR/} (absent)"
  fi
done
