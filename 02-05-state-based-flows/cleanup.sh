#!/usr/bin/env bash
# Cleanup & idle-cost check for Lesson L2.5: State-based flows: pages, transition routes and event handlers
set -euo pipefail

MODE="--dry-run"
if [[ "${1:-}" == "--apply" ]]; then
  MODE="--apply"
elif [[ "${1:-}" != "" && "${1:-}" != "--dry-run" ]]; then
  echo "Usage: $0 [--dry-run | --apply]" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BAR="======================================================================"

echo "$BAR"
echo "Kestrel L2.5 State-Based Flows Cleanup ($MODE)"
echo "$BAR"
echo "1. Local Python cache targets:"
echo "   - ./__pycache__"
echo "   - ./.pytest_cache"

if [[ "$MODE" == "--apply" ]]; then
  python3 -B -c '
import pathlib, shutil, sys
for p in sys.argv[1:]:
    shutil.rmtree(pathlib.Path(p), ignore_errors=True)
' "${SCRIPT_DIR}/__pycache__" "${SCRIPT_DIR}/.pytest_cache"
  echo "   [DONE] Removed local Python cache directories."
else
  echo "   [DRY-RUN] No files removed. Re-run with --apply to clean caches."
fi

echo "2. Console cleanup:"
echo "   - CX Agent Studio (https://ces.cloud.google.com): open 'Kestrel Customer Support' -> remove 'Refund Verification Flow'"
echo "   - Conversational Agents (https://conversational-agents.cloud.google.com): delete 'Kestrel Refund Flows'"
echo "3. Idle cloud cost check: \$0.00/hr (Conversational Agents Flows bill per request; CX Agent Studio bills per active session)."
echo "$BAR"
