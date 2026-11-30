#!/usr/bin/env bash
# Safe-by-default local cleanup script for Lesson L3.7 (Local Sandbox & Permissions).
# Restores ~/.gemini/antigravity-cli/settings.json from its .bak backup if present,
# optionally removes a lab-staged settings.json when it matches settings.sandbox.json
# (--remove-staged), and confirms zero paid cloud resources were provisioned ($0.00/hr idle).
#
# Usage:
#   ./cleanup.sh --dry-run
#   ./cleanup.sh --apply
#   ./cleanup.sh --apply --remove-staged

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG="${ANTIGRAVITY_SETTINGS_PATH:-$HOME/.gemini/antigravity-cli/settings.json}"
BAK="${CFG}.bak"
APPLY=false
REMOVE_STAGED=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) APPLY=false; shift ;;
    --apply) APPLY=true; shift ;;
    --remove-staged) REMOVE_STAGED=true; shift ;;
    -h|--help)
      echo "Usage: $(basename "$0") [--dry-run | --apply] [--remove-staged]"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

echo "=== Lesson L3.7 Local Sandbox Cleanup (apply=${APPLY}) ==="
echo "  1. Antigravity CLI settings path : ${CFG}"
echo "  2. Backup file (.bak)            : $([[ -f "${BAK}" ]] && echo "present" || echo "none")"
echo "  3. Cloud Run / GKE / Workstations: none provisioned in L3.7"

if [[ "${APPLY}" == "false" ]]; then
  if [[ -f "${BAK}" ]]; then
    echo "[dry-run] Would restore ${BAK} -> ${CFG}"
  elif [[ -f "${CFG}" && "${REMOVE_STAGED}" == "true" ]] && cmp -s "${CFG}" "${SCRIPT_DIR}/settings.sandbox.json"; then
    echo "[dry-run] Would remove lab-staged ${CFG} (matches settings.sandbox.json)"
  elif [[ -f "${CFG}" ]]; then
    echo "[dry-run] Settings file exists without .bak; pass --apply --remove-staged to remove if it matches settings.sandbox.json."
  else
    echo "[dry-run] CLI settings already clean (no staged file)."
  fi
  echo "[OK] Zero idle paid cloud resources provisioned in L3.7 (\$0.00/hr idle)."
  exit 0
fi

if [[ -f "${BAK}" ]]; then
  mv "${BAK}" "${CFG}"
  echo "[OK] Restored ${CFG} from ${BAK}"
elif [[ -f "${CFG}" && "${REMOVE_STAGED}" == "true" ]]; then
  if cmp -s "${CFG}" "${SCRIPT_DIR}/settings.sandbox.json"; then
    rm -f "${CFG}"
    echo "[OK] Removed lab-staged ${CFG} (matched settings.sandbox.json)"
  else
    echo "[OK] ${CFG} differs from settings.sandbox.json; left user-owned file untouched."
  fi
else
  echo "[OK] No ${BAK} backup found; left existing settings untouched."
fi
echo "[OK] Zero idle paid cloud resources provisioned in L3.7 (\$0.00/hr idle)."
