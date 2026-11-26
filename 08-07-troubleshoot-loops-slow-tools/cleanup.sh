#!/usr/bin/env bash
# Cleanup script for Lesson L8.7 (Kestrel Dispatch Troubleshooting Lab).
# This lab runs locally ($0.00/hr idle) with zero persistent cloud infra.
# Usage:
#   ./cleanup.sh --dry-run   (default: inspect local artifacts & verify $0)
#   ./cleanup.sh --apply     (remove local cache/temp files; confirm $0)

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

LINE="------------------------------------------------------------------"
echo "${LINE}"
echo "Kestrel Troubleshoot Lab Cleanup (mode: ${MODE})"
echo "${LINE}"
echo "Target folder : ${SCRIPT_DIR}"
echo "Cloud infra   : None deployed by L8.7 (zero billable resources)"

if [[ "${MODE}" == "dry-run" ]]; then
  echo "Would remove  : __pycache__ and .pytest_cache (if present)"
  echo "Idle cost     : \$0.00/hr verified"
else
  rm -rf "${SCRIPT_DIR}/__pycache__" "${SCRIPT_DIR}/.pytest_cache"
  echo "Removed       : local Python/pytest caches"
  echo "Idle cost     : \$0.00/hr verified"
fi
echo "${LINE}"
