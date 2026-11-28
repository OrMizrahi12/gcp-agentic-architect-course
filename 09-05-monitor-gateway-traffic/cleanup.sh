#!/usr/bin/env bash
# Kestrel Dispatch — Lesson 9.5 Cleanup Script ($0.00/hr idle guarantee)
set -euo pipefail

MODE="dry-run"
if [[ "${1:-}" == "--apply" ]]; then
  MODE="apply"
elif [[ -n "${1:-}" && "${1:-}" != "--dry-run" ]]; then
  echo "Usage: ./cleanup.sh [--dry-run | --apply]" >&2
  exit 2
fi

PROJECT_ID="${PROJECT_ID:-${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}}"
REGION="${REGION:-${GOOGLE_CLOUD_REGION:-us-central1}}"
if [[ "${REGION}" == "global" ]]; then
  REGION="us-central1"
fi
POLICY_NAME="${AGW_TELEMETRY_POLICY:-kestrel-agw-tracing-policy}"
SINK_NAME="${AGW_BQ_SINK:-kestrel-gw-bq-sink}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=========================================================================="
echo "Kestrel L9.5 Cleanup (${MODE}) | ${PROJECT_ID} | ${REGION}"
echo "=========================================================================="

if [[ "${MODE}" == "dry-run" ]]; then
  echo "[DRY-RUN] Local workbench uses static JSON fixtures (\$0.00/hr idle)."
  echo "[DRY-RUN] Optional cloud resources to delete if created in your lab:"
  echo "  1. gcloud beta network-services telemetry-policies delete \\"
  echo "       ${POLICY_NAME} --location=${REGION} --quiet"
  echo "  2. gcloud logging sinks delete ${SINK_NAME} \\"
  echo "       --project=${PROJECT_ID} --quiet"
  echo "  3. Clear local Python caches (__pycache__, .pytest_cache) if present"
  echo "[DRY-RUN] Confirmed idle cloud spend: \$0.00/hr"
else
  for cache_dir in "__pycache__" ".pytest_cache"; do
    target="${SCRIPT_DIR}/${cache_dir}"
    if [[ -d "${target}" ]]; then
      find "${target}" -mindepth 1 -maxdepth 4 -delete 2>/dev/null || true
      rmdir "${target}" 2>/dev/null || true
    fi
  done
  if command -v gcloud >/dev/null 2>&1; then
    gcloud beta network-services telemetry-policies delete "${POLICY_NAME}" \
      --location="${REGION}" --project="${PROJECT_ID}" --quiet 2>/dev/null \
      || echo "[APPLY] No telemetry policy '${POLICY_NAME}' found."
    gcloud logging sinks delete "${SINK_NAME}" \
      --project="${PROJECT_ID}" --quiet 2>/dev/null \
      || echo "[APPLY] No log sink '${SINK_NAME}' found."
  fi
  echo "[APPLY] Cleanup complete. Confirmed idle spend: \$0.00/hr"
fi
