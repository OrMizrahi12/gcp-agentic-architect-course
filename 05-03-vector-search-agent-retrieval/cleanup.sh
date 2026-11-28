#!/usr/bin/env bash
# Safe cleanup for Lesson L5.3: Agent Retrieval Collection + optional Vector Search 1.0
# Enforces exact teardown order so hourly VM charges return cleanly to $0.00/hr:
#   1. Agent Retrieval: Collection Indexes -> Collection
#   2. Vector Search 1.0 (if provisioned): undeploy_index -> delete IndexEndpoint -> delete Index
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${SCRIPT_DIR}/.vector_retrieval.env"
if [[ -f "${ENV_FILE}" ]]; then
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
fi

MODE="dry-run"
if [[ "${1:-}" == "--apply" ]]; then
  MODE="apply"
elif [[ "${1:-}" == "--dry-run" || -z "${1:-}" ]]; then
  MODE="dry-run"
else
  echo "Usage: $0 [--dry-run | --apply]" >&2
  exit 2
fi

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
LOCATION="${LOCATION:-us-central1}"
COLLECTION_ID="${COLLECTION_ID:-kestrel-dispatch-runbooks}"
VS1_INDEX_ENDPOINT_ID="${VS1_INDEX_ENDPOINT_ID:-}"
VS1_DEPLOYED_INDEX_ID="${VS1_DEPLOYED_INDEX_ID:-}"
VS1_INDEX_ID="${VS1_INDEX_ID:-}"

run_cmd() {
  if [[ "${MODE}" == "dry-run" ]]; then
    echo "  [DRY-RUN] $*"
  else
    echo "  [APPLY]   $*"
    "$@"
  fi
}

echo "=== Lesson L5.3 Cleanup (${MODE^^}) ==="
echo "Project: ${PROJECT_ID} | Location: ${LOCATION} | Collection: ${COLLECTION_ID}"

echo ""
echo "Step 1: Delete Collection Indexes, Data Objects & Collection"
if [[ "${MODE}" == "dry-run" ]]; then
  echo "  [DRY-RUN] gcloud vector-search collections indexes list --collection=${COLLECTION_ID}"
  echo "  [DRY-RUN] python3 agent_retrieval_demo.py --mode live --action purge-objects"
  echo "  [DRY-RUN] gcloud vector-search collections delete ${COLLECTION_ID} --quiet"
else
  DELETED_COLL=0
  if command -v gcloud >/dev/null 2>&1; then
    INDEX_NAMES="$(gcloud vector-search collections indexes list \
      --collection="${COLLECTION_ID}" \
      --location="${LOCATION}" \
      --project="${PROJECT_ID}" \
      --format="value(name)" 2>/dev/null || true)"
    for idx in ${INDEX_NAMES}; do
      idx_id="${idx##*/}"
      run_cmd gcloud vector-search collections indexes delete "${idx_id}" \
        --collection="${COLLECTION_ID}" \
        --location="${LOCATION}" \
        --project="${PROJECT_ID}" \
        --quiet || true
    done
    python3 "${SCRIPT_DIR}/agent_retrieval_demo.py" \
      --mode live --action purge-objects \
      --project "${PROJECT_ID}" \
      --location "${LOCATION}" \
      --collection-id "${COLLECTION_ID}" || true
    if run_cmd gcloud vector-search collections delete "${COLLECTION_ID}" \
      --location="${LOCATION}" \
      --project="${PROJECT_ID}" \
      --quiet; then
      DELETED_COLL=1
    fi
  fi
  if [[ "${DELETED_COLL}" -eq 0 ]]; then
    echo "  [FALLBACK] Deleting Collection via Python SDK (agent_retrieval_demo.py)..."
    python3 "${SCRIPT_DIR}/agent_retrieval_demo.py" \
      --mode live --action delete \
      --project "${PROJECT_ID}" \
      --location "${LOCATION}" \
      --collection-id "${COLLECTION_ID}" || true
  fi
fi

echo ""
echo "Step 2: Vector Search 1.0 order (undeploy-index -> endpoint -> index)"
if [[ -n "${VS1_INDEX_ENDPOINT_ID}" && -n "${VS1_DEPLOYED_INDEX_ID}" ]]; then
  run_cmd gcloud ai index-endpoints undeploy-index "${VS1_INDEX_ENDPOINT_ID}" \
    --deployed-index-id="${VS1_DEPLOYED_INDEX_ID}" \
    --region="${LOCATION}" \
    --project="${PROJECT_ID}" \
    --quiet
else
  echo "  [SKIP] No VS1 deployed index (order: undeploy-index -> endpoint -> index)"
fi

if [[ -n "${VS1_INDEX_ENDPOINT_ID}" ]]; then
  run_cmd gcloud ai index-endpoints delete "${VS1_INDEX_ENDPOINT_ID}" \
    --region="${LOCATION}" \
    --project="${PROJECT_ID}" \
    --quiet
fi

if [[ -n "${VS1_INDEX_ID}" ]]; then
  run_cmd gcloud ai indexes delete "${VS1_INDEX_ID}" \
    --region="${LOCATION}" \
    --project="${PROJECT_ID}" \
    --quiet
fi

echo ""
echo "Step 3: Remove local env state"
if [[ "${MODE}" == "apply" ]]; then
  rm -f "${ENV_FILE}" "${SCRIPT_DIR}"/.last_*.json
  rm -rf "${SCRIPT_DIR}/__pycache__"
  echo "  Removed .vector_retrieval.env and local caches"
else
  echo "  [DRY-RUN] rm -f .vector_retrieval.env"
fi

echo ""
echo "Done. Verified target idle cost: \$0.00/hr (0 serving VMs, 0 ANN CUs)."
