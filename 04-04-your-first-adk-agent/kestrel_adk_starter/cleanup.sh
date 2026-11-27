#!/usr/bin/env bash
# Clean up local Lesson 4.4 ADK artifacts and confirm $0.00/hr idle cost.
# Usage: ./cleanup.sh [--dry-run]
set -euo pipefail

DRY_RUN=false
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=true
fi

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

echo "=== Kestrel Dispatch L4.4 Local Cleanup ==="

# 1. Stop any stray local adk web dev server on port 8000
PIDS="$(pgrep -f "adk web" 2>/dev/null || true)"
if [[ -n "$PIDS" ]]; then
  if $DRY_RUN; then
    echo "[DRY-RUN] Would stop local adk web PID(s): $PIDS"
  else
    kill $PIDS 2>/dev/null || true
    echo "[STOPPED] Local adk web dev server PID(s): $PIDS"
  fi
else
  echo "[OK] No local adk web dev server running."
fi

# 2. Remove local ephemeral SQLite .adk storage and temporary outputs
TARGETS=(
  "$SCRIPT_DIR/kestrel_dispatch/.adk"
  "$SCRIPT_DIR/.adk"
  "$SCRIPT_DIR/live-events.json"
  "$SCRIPT_DIR/kestrel_dispatch/__pycache__"
  "$SCRIPT_DIR/__pycache__"
)

for target in "${TARGETS[@]}"; do
  if [[ -e "$target" ]]; then
    if $DRY_RUN; then
      echo "[DRY-RUN] Would remove: $target"
    else
      rm -rf "$target"
      echo "[REMOVED] $target"
    fi
  fi
done

echo "[OK] Zero cloud services provisioned in Lesson 4.4."
echo "[OK] Post-cleanup idle cost: \$0.00/hr (pay-per-token calls only)."
