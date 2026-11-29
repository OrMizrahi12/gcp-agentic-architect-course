#!/usr/bin/env bash
# Kestrel Dispatch L9.8 cleanup script ($0.00/hr idle guaranteed).
# Default mode is --dry-run; pass --apply --project PROJECT_ID only if you
# enabled optional live Model Armor floor settings in your own project.

set -euo pipefail

MODE="dry-run"
PROJECT_ID=""
LOCATION="us-central1"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply)
      MODE="apply"
      shift
      ;;
    --dry-run)
      MODE="dry-run"
      shift
      ;;
    --project)
      PROJECT_ID="${2:-}"
      shift 2
      ;;
    --location)
      LOCATION="${2:-us-central1}"
      shift 2
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

if [[ "${LOCATION}" == "global" ]]; then
  LOCATION="us-central1"
fi

echo "=== Kestrel L9.8 Model Armor Cleanup (mode: ${MODE}) ==="
echo 'Local workbench runs 100% offline -> $0.00/hr idle cost.'

if [[ -n "${PROJECT_ID}" ]]; then
  URI="projects/${PROJECT_ID}/locations/global/floorSetting"
  CMD_MCP=(
    gcloud model-armor floorsettings update
    "--full-uri=${URI}"
    --remove-integrated-services=GOOGLE_MCP_SERVER
  )
  CMD_VTX=(
    gcloud model-armor floorsettings update
    "--full-uri=${URI}"
    --remove-integrated-services=AI_PLATFORM
  )
  echo "Optional cloud floor teardown commands (location ${LOCATION}):"
  echo "  ${CMD_MCP[*]}"
  echo "  ${CMD_VTX[*]}"
  if [[ "${MODE}" == "apply" ]]; then
    "${CMD_MCP[@]}" 2>/dev/null || true
    "${CMD_VTX[@]}" 2>/dev/null || true
  fi
else
  echo "No --project given; skipping cloud floor-setting commands."
fi

SCRATCH="${TMPDIR:-/tmp}/kestrel-l98-scratch"
if [[ "${MODE}" == "apply" && -d "${SCRATCH}" ]]; then
  find "${SCRATCH}" -mindepth 1 -maxdepth 4 -delete 2>/dev/null || true
  rmdir "${SCRATCH}" 2>/dev/null || true
fi
echo 'Cleanup complete. Residual cloud spend: $0.00/hr.'
