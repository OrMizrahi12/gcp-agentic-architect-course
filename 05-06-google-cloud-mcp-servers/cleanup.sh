#!/usr/bin/env bash
# Lesson 5.6: Clean up Kestrel Couriers BigQuery dataset to guarantee $0.00/hr idle cost.
# Safe by default: previews actions unless --apply is passed (or --dry-run explicitly).
set -euo pipefail
export PYTHONWARNINGS="ignore"

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
DATASET_ID="${DATASET_ID:-kestrel_ops}"
APPLY=0
DISABLE_API=0

usage() {
  cat <<'USAGE'
Usage: ./cleanup.sh [--apply] [--dry-run] [--disable-api] [--project ID]

Options:
  --apply        Actually delete the BigQuery dataset (default: dry-run preview)
  --dry-run      Print commands without executing them
  --disable-api  Also disable bigquery.googleapis.com (optional; off by default)
  --project ID   Google Cloud project ID (default: $PROJECT_ID or kestrel-paa-lab)
  -h, --help     Show this help
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=1; shift ;;
    --dry-run) APPLY=0; shift ;;
    --disable-api) DISABLE_API=1; shift ;;
    --project) PROJECT_ID="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

run_cmd() {
  if [[ "$APPLY" -eq 0 ]]; then
    printf '[dry-run] %s\n' "$*"
  else
    "$@"
  fi
}

echo "== Lesson 5.6 Cleanup (project: ${PROJECT_ID}) =="
run_cmd bq --project_id="$PROJECT_ID" rm -r -f -d "${PROJECT_ID}:${DATASET_ID}"
if [[ "$APPLY" -eq 1 ]]; then
  echo "Deleted BigQuery dataset: ${PROJECT_ID}:${DATASET_ID}"
fi

if [[ "$DISABLE_API" -eq 1 ]]; then
  echo "Disabling BigQuery API (and its managed remote MCP endpoint)..."
  run_cmd gcloud services disable bigquery.googleapis.com --project="$PROJECT_ID"
else
  echo "Keeping bigquery.googleapis.com enabled (\$0.00/hr idle)."
fi

if [[ "$APPLY" -eq 1 ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  rm -rf "${SCRIPT_DIR}/__pycache__" "${SCRIPT_DIR}/kestrel_mcp_agent/__pycache__"
fi

echo "Cleanup complete. Idle cost: \$0.00/hr (managed MCP has zero idle fee)."
