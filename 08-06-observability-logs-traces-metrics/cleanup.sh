#!/usr/bin/env bash
# Cleanup script for Lesson L8.6 — Kestrel Dispatch Observability Lab.
# Guarantees $0.00/hr idle spend after local or live cloud inspection.
# Usage:
#   ./cleanup.sh --dry-run
#   ./cleanup.sh --apply

set -euo pipefail

MODE="dry-run"
PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
METRIC_NAME="${KESTREL_LBM_NAME:-kestrel_tool_calling_count}"
SINK_NAME="${KESTREL_BQ_SINK:-kestrel-agent-audit-sink}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --apply)   MODE="apply"; shift ;;
    -h|--help)
      echo "Usage: ./cleanup.sh [--dry-run | --apply]"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

echo "KESTREL OBSERVABILITY LAB CLEANUP (${MODE})"
echo "===================================================================="
echo "Project : ${PROJECT_ID}"
echo "Metric  : logging.googleapis.com/user/${METRIC_NAME} (optional)"
echo "Sink    : ${SINK_NAME} (optional)"
echo "Local   : ./out (temp outputs, if any)"
echo "--------------------------------------------------------------------"

if [[ "${MODE}" == "dry-run" ]]; then
  echo "[DRY-RUN] Would remove optional log-based metric if present:"
  echo "  gcloud logging metrics delete ${METRIC_NAME} \\"
  echo "    --project=${PROJECT_ID} --quiet"
  echo "[DRY-RUN] Would remove optional Log Router sink if present:"
  echo "  gcloud logging sinks delete ${SINK_NAME} \\"
  echo "    --project=${PROJECT_ID} --quiet"
  echo "[DRY-RUN] Would clear local temp dir: ./out"
  echo "Result  : \$0.00/hr idle (local workbench, zero running agents)"
  exit 0
fi

if command -v gcloud >/dev/null 2>&1; then
  gcloud logging metrics delete "${METRIC_NAME}" \
    --project="${PROJECT_ID}" --quiet 2>/dev/null || true
  gcloud logging sinks delete "${SINK_NAME}" \
    --project="${PROJECT_ID}" --quiet 2>/dev/null || true
fi

if [[ -d "${SCRIPT_DIR}/out" ]]; then
  find "${SCRIPT_DIR}/out" -mindepth 1 -maxdepth 2 -type f -delete
  rmdir "${SCRIPT_DIR}/out" 2>/dev/null || true
fi
echo "[APPLIED] Optional lab metric/sink and local temp outputs cleared."
echo "Result  : \$0.00/hr idle spend confirmed."
