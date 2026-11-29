#!/usr/bin/env bash
# Cleanup script for Lesson L2.3: Workflow Builder triggers & approvals
# Local workbench is $0.00/hr idle; no cloud resources are provisioned.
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
echo "Kestrel L2.3 Cleanup ($MODE)"
echo "$BAR"
echo "1. Local workbench cache targets:"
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

echo "2. Optional Gemini Enterprise seat cleanup (if you tested live):"
echo "   - Open Workflow -> Version history -> Actions -> Turn off"
echo "   - Turning off removes schedules and event triggers immediately."
echo "3. Idle cloud cost check: \$0.00/hr (zero GCP resources created)."
echo "$BAR"
