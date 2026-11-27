#!/usr/bin/env bash
# Lesson 7.3 — Clean up temporary eval outputs (idle cost: $0.00/hr).
set -euo pipefail

MODE="dry-run"
if [[ "${1:-}" == "--apply" ]]; then
  MODE="apply"
elif [[ "${1:-}" != "" && "${1:-}" != "--dry-run" ]]; then
  echo "Usage: $0 [--dry-run|--apply]" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EVAL_GCS_PREFIX="${EVAL_GCS_PREFIX:-}"

echo "=== Lesson 7.3 Cleanup ($MODE) ==="
echo "Idle cloud cost: \$0.00/hr (pay-per-token judge calls only)."

if [[ -n "$EVAL_GCS_PREFIX" ]]; then
  if [[ "$MODE" == "apply" ]]; then
    echo "Deleting temporary GCS eval objects: $EVAL_GCS_PREFIX"
    gcloud storage rm --recursive "$EVAL_GCS_PREFIX" || true
  else
    echo "[dry-run] Would run: gcloud storage rm --recursive \\"
    echo "          $EVAL_GCS_PREFIX"
  fi
else
  echo "EVAL_GCS_PREFIX unset: no temporary GCS batch bucket objects."
fi

CACHE_DIR="$SCRIPT_DIR/__pycache__"
if [[ -d "$CACHE_DIR" ]]; then
  if [[ "$MODE" == "apply" ]]; then
    echo "Removing local cache: __pycache__"
    rm -rf "$CACHE_DIR"
  else
    echo "[dry-run] Would remove local cache: __pycache__"
  fi
else
  echo "Local workspace already clean (no __pycache__)."
fi

echo "Cleanup check complete."
