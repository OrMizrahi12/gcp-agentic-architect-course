#!/usr/bin/env bash
# Cleanup for Lesson 7.7: delete OnlineEvaluator monitors, Cloud Monitoring
# quality alert policies, and local generated artifacts back to $0.00/hr.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
REGION="${REGION:-us-central1}"
DRY_RUN=1
API="https://${REGION}-aiplatform.googleapis.com/v1beta1"
PARENT="projects/${PROJECT_ID}/locations/${REGION}"

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --apply)   DRY_RUN=0 ;;
    -h|--help)
      echo "Usage: ./cleanup.sh [--dry-run | --apply]"
      exit 0 ;;
    *)
      echo "Unknown flag: $arg" >&2
      exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

echo "=== Kestrel L7.7 Cleanup (mode: $([[ $DRY_RUN -eq 1 ]] && echo DRY-RUN || echo APPLY)) ==="
echo "Project : ${PROJECT_ID} (${REGION})"

run_or_print() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "  [DRY-RUN] $*"
  else
    eval "$@"
  fi
}

echo ""
echo "[1/3] Suspend & delete live OnlineEvaluator monitors (REST v1beta1)"
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "  [DRY-RUN] GET  .../locations/${REGION}/onlineEvaluators"
  echo "  [DRY-RUN] POST .../onlineEvaluators/<ID>:suspend"
  echo "  [DRY-RUN] DEL  .../onlineEvaluators/<ID>"
else
  TOKEN="$(gcloud auth print-access-token)"
  MONS="$(curl -sS -H "Authorization: Bearer ${TOKEN}" \
    "${API}/${PARENT}/onlineEvaluators" | python3 -c \
    'import sys,json; d=json.load(sys.stdin);
for m in d.get("onlineEvaluators",[]):
    if m.get("displayName","").startswith("kestrel-dispatch-"):
        print(m["name"])')"
  for MNAME in $MONS; do
    curl -sS -X POST -H "Authorization: Bearer ${TOKEN}" \
      "${API}/${MNAME}:suspend" >/dev/null || true
    curl -sS -X DELETE -H "Authorization: Bearer ${TOKEN}" \
      "${API}/${MNAME}" >/dev/null
    echo "  Deleted monitor: ${MNAME}"
  done
  [[ -z "${MONS}" ]] && echo "  No live Kestrel OnlineEvaluators found."
fi

echo ""
echo "[2/3] Delete Kestrel Cloud Monitoring quality alert policies"
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "  [DRY-RUN] gcloud monitoring policies list --project=${PROJECT_ID}"
  echo "  [DRY-RUN] gcloud monitoring policies delete <POLICY_ID> --quiet"
else
  POLS="$(gcloud monitoring policies list --project="${PROJECT_ID}" \
    --filter='displayName:"Kestrel Dispatch"' --format='value(name)')"
  for PID in $POLS; do
    gcloud monitoring policies delete "${PID}" \
      --project="${PROJECT_ID}" --quiet
    echo "  Deleted alert policy: ${PID}"
  done
  [[ -z "${POLS}" ]] && echo "  No live Kestrel alert policies found."
fi

echo ""
echo "[3/3] Clear local generated simulation outputs (out/)"
if [[ -d "${SCRIPT_DIR}/out" ]]; then
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "  [DRY-RUN] find out/ -maxdepth 1 -type f -delete"
  else
    find "${SCRIPT_DIR}/out" -maxdepth 1 -type f -delete
    echo "  Cleared out/ files."
  fi
else
  echo "  No local out/ artifacts to remove."
fi

echo ""
echo "Idle cloud cost after cleanup: \$0.00/hr (no active judges or alerts)."
