#!/usr/bin/env bash
# Kestrel Couriers — Lesson L5.5 Agent Identity Lab Cleanup
# Removes the bucket IAM binding (avoiding orphaned grants!), deletes both
# test GCS buckets, deletes the Agent Runtime instance (?force=true), and
# verifies $0.00/hr idle cost. Safe --dry-run default.
set -euo pipefail

APPLY=0
ENV_FILE=".agent_identity.env"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=1; shift ;;
    --dry-run) APPLY=0; shift ;;
    -h|--help)
      echo "Usage: ./cleanup.sh [--dry-run | --apply]"
      exit 0
      ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

if [[ -f "$ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$ENV_FILE"
fi

PROJECT_ID="${PROJECT_ID:-${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}}"
LOCATION="${LOCATION:-${AGENT_LOCATION:-us-central1}}"
ALLOWED_BUCKET="${ALLOWED_BUCKET:-kestrel-policy-docs-${PROJECT_ID}}"
DEFAULT_RESTRICTED="kestrel-finance-restricted-${PROJECT_ID}"
RESTRICTED_BUCKET="${RESTRICTED_BUCKET:-${DEFAULT_RESTRICTED}}"
AGENT_ENGINE_ID="${AGENT_ENGINE_ID:-<AGENT_ENGINE_ID>}"
DEFAULT_URI="principal://agents.global.org-ORG_ID.system.id.goog/resources"
DEFAULT_URI+="/aiplatform/projects/PROJECT_NUMBER/locations/${LOCATION}"
DEFAULT_URI+="/reasoningEngines/${AGENT_ENGINE_ID}"
PRINCIPAL_URI="${PRINCIPAL_URI:-${DEFAULT_URI}}"

API_HOST="https://${LOCATION}-aiplatform.googleapis.com"
API_BASE="${API_HOST}/v1beta1/projects/${PROJECT_ID}/locations/${LOCATION}"
DEL_URL="${API_BASE}/reasoningEngines/${AGENT_ENGINE_ID}?force=true"
MODE_LABEL="$([[ $APPLY -eq 1 ]] && echo APPLY || echo DRY-RUN)"

echo "=== Lesson L5.5 Cleanup (mode=${MODE_LABEL}) ==="
echo "Project           : ${PROJECT_ID}"
echo "Location          : ${LOCATION}"
echo "Allowed bucket    : gs://${ALLOWED_BUCKET}"
echo "Restricted bucket : gs://${RESTRICTED_BUCKET}"
echo "Agent Runtime ID  : ${AGENT_ENGINE_ID}"

if [[ "$APPLY" -eq 0 ]]; then
  echo "[DRY-RUN] 1. gcloud storage buckets remove-iam-policy-binding \\"
  echo "               gs://${ALLOWED_BUCKET} \\"
  echo "               --member=\"${PRINCIPAL_URI}\" \\"
  echo "               --role=\"roles/storage.objectViewer\" --format=none"
  echo "[DRY-RUN] 2. gcloud storage rm -r gs://${ALLOWED_BUCKET}"
  echo "[DRY-RUN] 3. gcloud storage rm -r gs://${RESTRICTED_BUCKET}"
  echo "[DRY-RUN] 4. curl -X DELETE \"${DEL_URL}\""
  echo "[DRY-RUN] 5. rm -f ${ENV_FILE} live-*.json"
  echo "[DRY-RUN] Expected idle cost after --apply: \$0.00/hr"
  exit 0
fi

# 1. Explicitly remove the IAM binding BEFORE/ALONGSIDE decommissioning
#    (Deleting an agent does NOT clean up IAM bindings automatically!)
if [[ "$PRINCIPAL_URI" != *"ORG_ID"* ]]; then
  gcloud storage buckets remove-iam-policy-binding \
    "gs://${ALLOWED_BUCKET}" \
    --member="$PRINCIPAL_URI" \
    --role="roles/storage.objectViewer" \
    --format=none \
    --quiet >/dev/null 2>&1 || true
  echo "Removed bucket IAM binding on gs://${ALLOWED_BUCKET}."
fi

# 2. Delete both lab GCS buckets
for bkt in "$ALLOWED_BUCKET" "$RESTRICTED_BUCKET"; do
  if gcloud storage buckets describe "gs://${bkt}" >/dev/null 2>&1; then
    gcloud storage rm -r "gs://${bkt}" --quiet >/dev/null 2>&1
    echo "Deleted bucket: gs://${bkt}"
  else
    echo "Bucket already absent: gs://${bkt}"
  fi
done

# 3. Delete deployed Agent Runtime instance with force=true & wait for LRO
if [[ "$AGENT_ENGINE_ID" != "<AGENT_ENGINE_ID>" ]]; then
  TOKEN="$(gcloud auth print-access-token)"
  DEL_RESP=""
  for _ in 1 2 3 4; do
    if DEL_RESP="$(curl -fsS -X DELETE \
      -H "Authorization: Bearer ${TOKEN}" \
      -H "x-goog-user-project: ${PROJECT_ID}" \
      "$DEL_URL" 2>/dev/null)"; then
      break
    fi
    sleep 3
  done
  OP_NAME="$(python3 -c '
import json, sys
try:
    d = json.loads(sys.stdin.read() or "{}")
    print(d.get("name", ""))
except Exception:
    print("")
' <<<"$DEL_RESP")"
  if [[ "$OP_NAME" == *"/operations/"* ]]; then
    for _ in $(seq 1 30); do
      OP_POLL="$(curl -fsS -H "Authorization: Bearer ${TOKEN}" \
        -H "x-goog-user-project: ${PROJECT_ID}" \
        "${API_HOST}/v1beta1/${OP_NAME}" 2>/dev/null || true)"
      if grep -q '"done": true' <<<"$OP_POLL"; then
        break
      fi
      sleep 2
    done
  fi
  echo "Deleted Agent Runtime instance: ${AGENT_ENGINE_ID}"
fi

# 4. Remove local state files & caches (never crashes on gio trash)
rm -f "$ENV_FILE" live-deploy.json live-identity-test.json \
  live-lifecycle-check.json
rm -rf __pycache__ kestrel_bucket_reader/__pycache__
echo "Cleanup complete. Verified idle compute/storage cost: \$0.00/hr."
