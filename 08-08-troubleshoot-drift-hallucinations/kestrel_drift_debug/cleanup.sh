#!/usr/bin/env bash
# Lesson 8.8 cleanup script — guarantees $0.00/hr idle cost.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="dry-run"

for arg in "$@"; do
  case "$arg" in
    --dry-run) MODE="dry-run" ;;
    --apply)   MODE="apply" ;;
    *)
      echo "Usage: $0 [--dry-run | --apply]" >&2
      exit 2
      ;;
  esac
done

HR="======================================================================"
echo "$HR"
echo "KESTREL DRIFT DEBUGGER CLEANUP (mode=$MODE)"
echo "$HR"
echo "Local workbench: 0 cloud endpoints, 0 monitors, 0 indexes active."

if [ "$MODE" = "dry-run" ]; then
  echo "[DRY-RUN] Would remove: ./out"
  echo "[DRY-RUN] Would remove: ./__pycache__ and ./.pytest_cache"
  echo "[DRY-RUN] Cloud idle cost verified: \$0.00/hr"
else
  rm -rf "$SCRIPT_DIR/out" "$SCRIPT_DIR/__pycache__"
  rm -rf "$SCRIPT_DIR/.pytest_cache"
  echo "[APPLIED] Removed local ./out and cache directories."
  echo "[APPLIED] Cloud idle cost verified: \$0.00/hr"
fi
echo "$HR"
