#!/usr/bin/env bash
# Idempotent cleanup script for Lesson L3.6 (Skill Registry).
# Deletes the published skill (and all immutable revisions) in the configured
# regional Skill Registry endpoint and removes local state files so ongoing
# cloud spend returns to $0.00/hr.
# Safe by default: pass --apply to execute deletions.
#
# Usage:
#   ./cleanup.sh --dry-run
#   ./cleanup.sh --apply

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo kestrel-paa-lab)}"
LOCATION="${LOCATION:-us-central1}"
if [[ "${LOCATION}" == "global" ]]; then
  echo "WARN: LOCATION=global is invalid for Skill Registry; using us-central1." >&2
  LOCATION="us-central1"
fi
SKILL_ID="${SKILL_ID:-kestrel-parcel-review}"
STATE_FILE="${STATE_FILE:-${SCRIPT_DIR}/.skill_registry_state.env}"
APPLY=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) APPLY=false; shift ;;
    --apply) APPLY=true; shift ;;
    --project) PROJECT_ID="$2"; shift 2 ;;
    --location) LOCATION="$2"; shift 2 ;;
    --skill-id) SKILL_ID="$2"; shift 2 ;;
    -h|--help)
      echo "Usage: $(basename "$0") [--dry-run | --apply] [--project ID] [--location REGION] [--skill-id ID]"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

if [[ "${LOCATION}" == "global" ]]; then
  echo "WARN: LOCATION=global is invalid for Skill Registry; using us-central1." >&2
  LOCATION="us-central1"
fi

if [[ -f "${STATE_FILE}" ]]; then
  # shellcheck disable=SC1090
  source "${STATE_FILE}"
fi

echo "=== Lesson L3.6 Skill Registry Cleanup (apply=${APPLY}, project=${PROJECT_ID}, location=${LOCATION}, skill=${SKILL_ID}) ==="

if [[ "${APPLY}" == "false" ]]; then
  echo "[dry-run] Would DELETE https://${LOCATION}-aiplatform.googleapis.com/v1beta1/projects/${PROJECT_ID}/locations/${LOCATION}/skills/${SKILL_ID}"
  if [[ -f "${STATE_FILE}" ]]; then
    echo "[dry-run] Would remove local state file: ${STATE_FILE}"
  else
    echo "[dry-run] Local state file already clean: ${STATE_FILE}"
  fi
  echo "DRY_RUN_OK: Re-run with --apply to delete the skill and verify \$0.00/hr ongoing spend."
  exit 0
fi

PROJECT_ID="${PROJECT_ID}" LOCATION="${LOCATION}" SKILL_ID="${SKILL_ID}" STATE_FILE="${STATE_FILE}" \
  bash "${SCRIPT_DIR}/publish_and_cleanup.sh" cleanup
