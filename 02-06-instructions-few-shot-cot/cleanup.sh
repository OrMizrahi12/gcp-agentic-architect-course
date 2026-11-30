#!/usr/bin/env bash
# Cleanup & idle-cost check for Lesson L2.6: Instructions, few-shot examples and chain-of-thought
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
echo "Kestrel L2.6 Prompt & CX Agent Studio Cleanup ($MODE)"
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

echo "2. CX Agent Studio console teardown (end of Module 2):"
echo "   - Open https://ces.cloud.google.com -> Agents list"
echo "   - Open three-dot menu on 'Kestrel Customer Support' -> Export agent (optional backup)"
echo "   - Open three-dot menu on 'Kestrel Customer Support' -> Delete agent -> confirm"
echo "3. Idle cloud cost check: \$0.00/hr (CX Agent Studio bills per active session only; zero idle resources)."
echo "$BAR"
