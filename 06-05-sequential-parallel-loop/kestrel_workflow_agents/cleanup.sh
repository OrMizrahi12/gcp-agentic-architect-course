#!/usr/bin/env bash
# Lesson 6.5 clean-up: local ADK workflow agents lab ($0.00/hr idle).
set -euo pipefail

MODE="${1:---dry-run}"
LAB_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]]; then
  echo "Usage: ./cleanup.sh [--dry-run | --apply]" >&2
  exit 2
fi

echo "=== Lesson 6.5 Cleanup ($MODE) ==="
echo "Lab directory               : kestrel_workflow_agents (local only)"
echo "Cloud resources provisioned : 0 (no GCE, Cloud Run, or Runtime)"

TARGETS=(
  "$LAB_DIR/__pycache__"
  "$LAB_DIR/kestrel_workflows/__pycache__"
  "$LAB_DIR/.pytest_cache"
  "$LAB_DIR/.workflow_trace.log"
)

FOUND=0
for item in "${TARGETS[@]}"; do
  if [[ -e "$item" ]]; then
    FOUND=1
    REL="${item#"$LAB_DIR/"}"
    if [[ "$MODE" == "--dry-run" ]]; then
      echo "[dry-run] Would remove      : $REL"
    else
      if command -v gio >/dev/null 2>&1; then
        gio trash "$item" 2>/dev/null || rm -r "$item"
      else
        rm -r "$item"
      fi
      echo "[apply] Removed             : $REL"
    fi
  fi
done

if [[ "$FOUND" -eq 0 ]]; then
  echo "Status                      : Already clean"
fi

echo "Idle compute & storage cost : \$0.00/hr"
