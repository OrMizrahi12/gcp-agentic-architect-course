#!/usr/bin/env bash
# Clean up Lesson 4.5 local mock REST API and ADK artifacts ($0.00/hr idle).
# Usage: ./cleanup.sh [--dry-run]
set -euo pipefail

DRY_RUN=false
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=true
fi

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

echo "=== Kestrel Dispatch L4.5 Local Cleanup ==="

# 1. Stop local mock_tracking_api.py on 127.0.0.1:8091
API_PIDS="$(pgrep -f "python3.*[m]ock_tracking_api.py" 2>/dev/null || true)"
if [[ -n "$API_PIDS" ]]; then
  if $DRY_RUN; then
    echo "[DRY-RUN] Would stop mock_tracking_api.py PID(s): $API_PIDS"
  else
    kill $API_PIDS 2>/dev/null || true
    echo "[STOPPED] mock_tracking_api.py PID(s): $API_PIDS"
  fi
else
  echo "[OK] No local mock_tracking_api.py server running."
fi

# 2. Stop any local adk web dev server on port 8000
WEB_PIDS="$(pgrep -f "[a]dk web" 2>/dev/null || true)"
if [[ -n "$WEB_PIDS" ]]; then
  if $DRY_RUN; then
    echo "[DRY-RUN] Would stop adk web PID(s): $WEB_PIDS"
  else
    kill $WEB_PIDS 2>/dev/null || true
    echo "[STOPPED] adk web dev server PID(s): $WEB_PIDS"
  fi
else
  echo "[OK] No local adk web dev server running."
fi

# 3. Remove local ephemeral ADK state and trace outputs
TARGETS=(
  "$SCRIPT_DIR/kestrel_dispatch/.adk"
  "$SCRIPT_DIR/.adk"
  "$SCRIPT_DIR/live-tools-trace.json"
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

echo "[OK] Zero cloud services provisioned in Lesson 4.5."
echo "[OK] Post-cleanup idle cost: \$0.00/hr (pay-per-token Gemini calls only)."
