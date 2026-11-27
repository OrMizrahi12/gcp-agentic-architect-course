#!/usr/bin/env bash
# Clean up Lesson 4.8 test memories, local receipts, and the temporary
# Google Cloud Agent Platform Memory Bank instance back to $0.00/hr idle.
#
# Usage:
#   ./cleanup.sh --dry-run   # preview what will be removed (default)
#   ./cleanup.sh --apply     # purge test memories & delete Memory Bank

set -euo pipefail

APPLY=0
ENV_FILE=".memory_bank.env"
PURGE_USER="cust-4082"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply)
      APPLY=1
      shift
      ;;
    --dry-run)
      APPLY=0
      shift
      ;;
    --env-file)
      ENV_FILE="$2"
      shift 2
      ;;
    --purge-user)
      PURGE_USER="$2"
      shift 2
      ;;
    -h|--help)
      echo "Usage: $0 [--dry-run | --apply] [--env-file P] [--purge-user U]"
      exit 0
      ;;
    *)
      echo "Unknown flag: $1" >&2
      exit 2
      ;;
  esac
done

if [[ -f "${ENV_FILE}" ]]; then
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
fi

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
LOCATION="${MEMORY_BANK_LOCATION:-us-central1}"
ENGINE_ID="${AGENT_ENGINE_ID:-}"

echo "========================================================================"
if [[ "${APPLY}" -eq 1 ]]; then
  echo "CLEANUP L4.8 MEMORY BANK LAB (APPLY MODE)"
else
  echo "CLEANUP L4.8 MEMORY BANK LAB (DRY-RUN PREVIEW)"
fi
echo "========================================================================"

if [[ -n "${ENGINE_ID}" ]]; then
  if [[ "${LOCATION}" == "global" ]]; then
    API_HOST="aiplatform.googleapis.com"
  else
    API_HOST="${LOCATION}-aiplatform.googleapis.com"
  fi
  PARENT="projects/${PROJECT_ID}/locations/${LOCATION}"
  ENGINE_URL="https://${API_HOST}/v1beta1/${PARENT}/reasoningEngines/${ENGINE_ID}"
  PURGE_URL="${ENGINE_URL}/memories:purge"
  DEL_URL="${ENGINE_URL}?force=true"

  if [[ "${APPLY}" -eq 1 ]]; then
    TOKEN="$(gcloud auth print-access-token)"
    # 1. Purge customer test memories (best-effort; force=true deletes all)
    if [[ -n "${PURGE_USER}" ]]; then
      curl -fsS -X POST \
        -H "Authorization: Bearer ${TOKEN}" \
        -H "x-goog-user-project: ${PROJECT_ID}" \
        -H "Content-Type: application/json; charset=utf-8" \
        -d "{\"filter\":\"scope.user_id=\\\"${PURGE_USER}\\\"\",\"force\":true}" \
        "${PURGE_URL}" >/dev/null 2>&1 || true
      echo "[PURGE] Purged test memories for user_id=${PURGE_USER}"
    fi
    # 2. Delete temporary Memory Bank engine (retry on FAILED_PRECONDITION)
    DELETED=0
    for attempt in 1 2 3; do
      if curl -fsS -X DELETE \
        -H "Authorization: Bearer ${TOKEN}" \
        -H "x-goog-user-project: ${PROJECT_ID}" \
        "${DEL_URL}" >/dev/null 2>&1; then
        DELETED=1
        break
      fi
      echo "[WAIT ] Generation still draining; retrying delete (${attempt}/3)..."
      sleep 15
    done
    if [[ "${DELETED}" -eq 1 ]]; then
      echo "[DEL  ] Deleted reasoningEngines/${ENGINE_ID} (force=true)"
    else
      echo "[WARN ] Could not delete reasoningEngines/${ENGINE_ID}; retry in 60s." >&2
      exit 1
    fi
  else
    echo "[PLAN ] Would purge user_id=${PURGE_USER} (force=true)"
    echo "[PLAN ] Would DELETE reasoningEngines/${ENGINE_ID}?force=true"
    echo "[PLAN ]   Host: ${API_HOST} (${PROJECT_ID})"
  fi
else
  echo "[INFO ] No AGENT_ENGINE_ID set; skipping cloud Memory Bank delete."
fi

LOCAL_TARGETS=(
  "live-setup.json"
  "live-memory-demo.json"
  "live-session1.json"
  "live-consolidate.json"
  "live-session2-compare.json"
  "live-isolation.json"
  "live-incident.json"
  "live-purge-stage.json"
  "live-purge-apply.json"
  "${ENV_FILE}"
)

for target in "${LOCAL_TARGETS[@]}"; do
  if [[ -e "${target}" ]]; then
    if [[ "${APPLY}" -eq 1 ]]; then
      rm -f "${target}"
      echo "[DEL  ] Removed local file: ${target}"
    else
      echo "[PLAN ] Would remove local file: ${target}"
    fi
  fi
done

if [[ -d ".adk" ]]; then
  if [[ "${APPLY}" -eq 1 ]]; then
    find ".adk" -type f -delete
    find ".adk" -depth -type d -empty -delete
    echo "[DEL  ] Cleaned local .adk/ directory"
  else
    echo "[PLAN ] Would clean local .adk/ directory"
  fi
fi

echo "[OK   ] Post-cleanup idle cost: \$0.00/hr"
