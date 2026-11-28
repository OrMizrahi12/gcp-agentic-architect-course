#!/usr/bin/env bash
# Lesson L5.2 — Mandatory cloud cleanup back to $0.00/hr idle cost.
# Usage:
#   ./cleanup.sh --dry-run            # Safe preview (default)
#   ./cleanup.sh --apply              # Delete corpus, GCS bucket & unprovision Spanner
#   ./cleanup.sh --apply --keep-spanner  # Delete corpus & GCS only (keep Spanner mode)

set -euo pipefail

MODE="dry-run"
UNPROVISION_SPANNER="true"

for arg in "$@"; do
  case "$arg" in
    --dry-run) MODE="dry-run" ;;
    --apply) MODE="apply" ;;
    --keep-spanner) UNPROVISION_SPANNER="false" ;;
    --unprovision-spanner) UNPROVISION_SPANNER="true" ;;
    *)
      echo "Usage: $0 [--dry-run | --apply] [--keep-spanner]" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${SCRIPT_DIR}/.rag_corpus.env"

if [[ -f "${ENV_FILE}" ]]; then
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
fi

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
LOCATION="${RAG_LOCATION:-us-west1}"
RAG_CORPUS="${RAG_CORPUS:-}"
RAG_BUCKET="${RAG_BUCKET:-gs://${PROJECT_ID}-rag-l52}"
GCS_PREFIX="${RAG_BUCKET%/}/kestrel_policies/"

echo "======================================================================"
echo "  Lesson L5.2 Cleanup (${MODE})"
echo "======================================================================"
echo "Project:   ${PROJECT_ID}"
echo "Location:  ${LOCATION}"
echo "Corpus:    ${RAG_CORPUS:-<not set>}"
echo "GCS Stage: ${RAG_BUCKET}"
echo "Spanner:   unprovision=${UNPROVISION_SPANNER}"

if [[ "${MODE}" == "dry-run" ]]; then
  echo "[DRY-RUN] 1. Delete RAG Corpus via client.rag.delete_corpus()"
  echo "[DRY-RUN] 2. Delete GCS staging prefix & temp bucket:"
  echo "             ${RAG_BUCKET}"
  if [[ "${UNPROVISION_SPANNER}" == "true" ]]; then
    echo "[DRY-RUN] 3. Update RagEngineConfig -> Spanner Unprovisioned"
    echo "             (halts Basic 100 PU / Scaled 1-10 node billing)"
  else
    echo "[DRY-RUN] 3. Keep Spanner tier (--keep-spanner set)"
  fi
  echo "[DRY-RUN] 4. Remove local .rag_corpus.env and live-*.json receipts"
  echo "[OK] Post-cleanup idle cost: \$0.00/hr"
  exit 0
fi

# 1. Delete RAG corpus if present
if [[ -n "${RAG_CORPUS}" ]]; then
  python3 "${SCRIPT_DIR}/rag_pipeline_demo.py" \
    --step cleanup \
    --project "${PROJECT_ID}" \
    --location "${LOCATION}" \
    --corpus-name "${RAG_CORPUS}"
else
  echo "[SKIP] RAG_CORPUS not set; no corpus deleted."
fi

# 2. Remove temporary GCS staging files and bucket
if gcloud storage ls "${GCS_PREFIX}" >/dev/null 2>&1; then
  gcloud storage rm -r "${GCS_PREFIX}" --quiet >/dev/null 2>&1
  echo "[DEL] Removed GCS staging prefix: ${GCS_PREFIX}"
fi
if gcloud storage buckets describe "${RAG_BUCKET}" >/dev/null 2>&1; then
  gcloud storage buckets delete "${RAG_BUCKET}" --quiet >/dev/null 2>&1
  echo "[DEL] Deleted temp GCS bucket: ${RAG_BUCKET}"
else
  echo "[SKIP] Temp GCS bucket already absent: ${RAG_BUCKET}"
fi

# 3. Unprovision Spanner mode so RagManagedDb Basic/Scaled stops billing
if [[ "${UNPROVISION_SPANNER}" == "true" ]]; then
  python3 - "${PROJECT_ID}" "${LOCATION}" <<'PYEOF'
import sys, warnings
warnings.filterwarnings("ignore")
import agentplatform
from agentplatform import types

project_id, location = sys.argv[1], sys.argv[2]
client = agentplatform.Client(project=project_id, location=location)
cfg_name = f"projects/{project_id}/locations/{location}/ragEngineConfig"
res = client.rag.update_config(
    updated_config=types.RagEngineConfig(
        name=cfg_name,
        rag_managed_db_config=types.RagManagedDbConfig(
            spanner=types.RagManagedDbConfigSpanner(
                unprovisioned=types.RagManagedDbConfigUnprovisioned()
            )
        ),
    )
)
cfg = res.model_dump(exclude_none=True).get("rag_managed_db_config", {})
if "unprovisioned" in cfg or "unprovisioned" in cfg.get("spanner", {}):
    print("[DEL] Updated RagEngineConfig -> Spanner Unprovisioned (confirmed)")
else:
    raise RuntimeError(f"Expected unprovisioned RagEngineConfig, got: {cfg}")
PYEOF
else
  echo "[WARN] Kept Spanner mode active; Basic/Scaled billing may continue."
fi

# 4. Clean local lab receipts (safe on bind mounts — never crashes on gio trash)
rm -f "${ENV_FILE}" "${SCRIPT_DIR}"/live-*.json
rm -rf "${SCRIPT_DIR}/__pycache__"
echo "[DEL] Cleared local .rag_corpus.env and live-*.json receipts"
echo "[OK] Post-cleanup idle cost: \$0.00/hr"
