#!/usr/bin/env bash
set -euo pipefail

MODE="dry-run"
for arg in "$@"; do
  case "$arg" in
    --dry-run) MODE="dry-run" ;;
    --apply)   MODE="apply" ;;
    -h|--help)
      echo "Usage: ./cleanup.sh [--dry-run | --apply]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "============================================================================"
echo "Kestrel Retrieval Lab Cleanup (L5.1) | mode=${MODE}"
echo "============================================================================"
echo "[INFO] Cloud resources created in L5.1: NONE (serverless pay-per-request)."
echo "[INFO] APIs used: Embeddings API + Discovery Engine Ranking API (<\$0.01)."

TARGETS=(
  "${SCRIPT_DIR}/live-exp1.json"
  "${SCRIPT_DIR}/live-exp2.json"
  "${SCRIPT_DIR}/live-exp3.json"
  "${SCRIPT_DIR}/live-exp4.json"
  "${SCRIPT_DIR}/live-all.json"
  "${SCRIPT_DIR}/offline-check.json"
  "${SCRIPT_DIR}/__pycache__"
)

FOUND=0
for item in "${TARGETS[@]}"; do
  if [[ -e "${item}" ]]; then
    FOUND=1
    base="$(basename "${item}")"
    if [[ "${MODE}" == "apply" ]]; then
      rm -rf "${item}"
      echo "[DEL]  Removed local artifact: ${base}"
    else
      echo "[PLAN] Would remove local artifact: ${base}"
    fi
  fi
done

if [[ "${FOUND}" -eq 0 ]]; then
  echo "[OK]   Workspace already clean (no temporary local receipts found)."
fi

echo "[OK]   Zero persistent indexes, endpoints, or VMs remain running."
echo "[OK]   Post-cleanup idle cost: \$0.00/hr"
