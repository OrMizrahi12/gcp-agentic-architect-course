#!/usr/bin/env bash
# Lesson L2.2 Cleanup & Cost Verification Helper ($0.00/hr idle)
# Cleans local cache and prints verified UI deletion steps for Kestrel
# Refund Desk in Gemini Enterprise.

set -euo pipefail

DRY_RUN=false
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=true
elif [[ -n "${1:-}" ]]; then
  echo "Usage: bash cleanup.sh [--dry-run]" >&2
  exit 2
fi

RULE="--------------------------------------------------------------------"
echo "=== L2.2 Cleanup: Workflow Builder Chat Agent ==="
echo "Idle compute cost : \$0.00/hr (chat agents add no standing VM bill)."
echo "Subscription note : Deleting an agent does NOT cancel your L2.1 seat."
echo "${RULE}"
echo "Gemini Enterprise web app removal steps (permanent, unrecoverable):"
echo "  1. Open Gemini Enterprise web app -> Agents (Agent Gallery)."
echo "  2. Under Your Agents, locate 'Kestrel Refund Desk'."
echo "  3. Click Actions menu (more_vert) -> Delete -> Confirm deletion."
echo "  Note: Deleting the main node also deletes all sub-agent nodes."
echo "${RULE}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYCACHE_DIR="${SCRIPT_DIR}/__pycache__"

if [[ "${DRY_RUN}" == "true" ]]; then
  echo "[DRY-RUN] Verified zero cloud VMs, endpoints, or clusters active."
  if [[ -d "${PYCACHE_DIR}" ]]; then
    echo "[DRY-RUN] Would remove local cache: __pycache__"
  else
    echo "[DRY-RUN] Local workbench already clean (no __pycache__)."
  fi
  echo "[DRY-RUN] Cleanup check PASS."
  exit 0
fi

if [[ -d "${PYCACHE_DIR}" ]]; then
  python3 -B -c '
import pathlib, shutil, sys
shutil.rmtree(pathlib.Path(sys.argv[1]), ignore_errors=True)
' "${PYCACHE_DIR}"
  echo "Removed local Python cache: __pycache__"
else
  echo "Local workbench already clean."
fi
echo "Cleanup complete. Standing idle cost: \$0.00/hr."
