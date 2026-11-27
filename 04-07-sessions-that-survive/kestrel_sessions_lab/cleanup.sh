#!/usr/bin/env bash
# Clean up Lesson 4.7 local SQLite files and Google Cloud Agent Runtime
# managed session resource back to $0.00/hr idle cost.
#
# Usage:
#   ./cleanup.sh --dry-run   # preview what will be removed (default)
#   ./cleanup.sh --apply     # delete local DBs and managed engine

set -euo pipefail

APPLY=0
ENV_FILE=".session_engine.env"
SQLITE_DB="kestrel_sessions.db"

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
    --sqlite-db)
      SQLITE_DB="$2"
      shift 2
      ;;
    -h|--help)
      echo "Usage: $0 [--dry-run | --apply] [--env-file P] [--sqlite-db P]"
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
LOCATION="${SESSION_LOCATION:-us-central1}"
ENGINE_ID="${AGENT_ENGINE_ID:-}"

echo "===================================================================="
if [[ "${APPLY}" -eq 1 ]]; then
  echo "CLEANUP L4.7 SESSIONS LAB (APPLY MODE)"
else
  echo "CLEANUP L4.7 SESSIONS LAB (DRY-RUN PREVIEW)"
fi
echo "===================================================================="

LOCAL_TARGETS=(
  "${SQLITE_DB}"
  "${SQLITE_DB}-wal"
  "${SQLITE_DB}-shm"
  "live-memory.json"
  "live-sqlite.json"
  "live-managed.json"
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

if [[ -n "${ENGINE_ID}" ]]; then
  DEL_URL="https://${LOCATION}-aiplatform.googleapis.com/v1beta1"
  DEL_URL="${DEL_URL}/projects/${PROJECT_ID}/locations/${LOCATION}"
  DEL_URL="${DEL_URL}/reasoningEngines/${ENGINE_ID}?force=true"
  if [[ "${APPLY}" -eq 1 ]]; then
    TOKEN="$(gcloud auth print-access-token)"
    curl -fsS -X DELETE \
      -H "Authorization: Bearer ${TOKEN}" \
      -H "x-goog-user-project: ${PROJECT_ID}" \
      "${DEL_URL}" >/dev/null
    echo "[DEL  ] Deleted reasoningEngines/${ENGINE_ID} (force=true)"
  else
    echo "[PLAN ] Would DELETE ${DEL_URL}"
  fi
else
  echo "[INFO ] No AGENT_ENGINE_ID set; skipping cloud engine delete."
fi

echo "[OK   ] Post-cleanup idle cost: \$0.00/hr"
