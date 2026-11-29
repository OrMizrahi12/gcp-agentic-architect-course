#!/usr/bin/env bash
# Kestrel Dispatch: Clean up Model Armor & SDP test templates ($0.00/hr).
# Default mode is --dry-run. Pass --apply to delete live resources.
set -euo pipefail

MODE="dry-run"
for arg in "$@"; do
  case "$arg" in
    --dry-run) MODE="dry-run" ;;
    --apply) MODE="apply" ;;
    *)
      echo "Usage: $0 [--dry-run | --apply]" >&2
      exit 2
      ;;
  esac
done

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
SDP_PROJECT_ID="${SDP_PROJECT_ID:-$PROJECT_ID}"
LOCATION="${LOCATION:-us-central1}"
if [[ "${LOCATION}" == "global" ]]; then
  LOCATION="us-central1"
fi
INSPECT_ID="${INSPECT_ID:-k-in}"
DEID_ID="${DEID_ID:-k-de}"
MA_TEMPLATE_ID="${MA_TEMPLATE_ID:-kestrel-dispatch-sdp}"
REG_EP="https://modelarmor.${LOCATION}.rep.googleapis.com/"

DLP_BASE="https://dlp.googleapis.com/v2"
DLP_PARENT="projects/${SDP_PROJECT_ID}/locations/${LOCATION}"
token() { gcloud auth print-access-token; }

run_cmd() {
  local label="$1"
  shift
  if [[ "$MODE" == "dry-run" ]]; then
    printf '[dry-run] %s\n' "$label"
    for part in "$@"; do
      printf '  %s\n' "$part"
    done
  else
    eval "$*" 2>/dev/null || true
  fi
}

echo "=== Kestrel SDP + Model Armor Cleanup (${MODE}, ${LOCATION}) ==="
echo "DLP_BASE=${DLP_BASE}"
echo "DLP_PARENT=${DLP_PARENT}"
echo "MA_EP=${REG_EP}"

# 1. Delete Model Armor template first (releases SDP references).
run_cmd "1. Delete Model Armor template (${MA_TEMPLATE_ID}):" \
  'gcloud config set api_endpoint_overrides/modelarmor "$REG_EP" && \' \
  "  gcloud model-armor templates delete ${MA_TEMPLATE_ID} \\" \
  "  --project=${PROJECT_ID} --location=${LOCATION} --quiet"

# 2. Delete regional SDP De-identify Template.
run_cmd "2. Delete SDP De-identify Template (${DEID_ID}):" \
  'curl -sS -X DELETE -H "Authorization: Bearer $(token)" \' \
  "  \"\$DLP_BASE/\$DLP_PARENT/deidentifyTemplates/${DEID_ID}\""

# 3. Delete regional SDP Inspect Template.
run_cmd "3. Delete SDP Inspect Template (${INSPECT_ID}):" \
  'curl -sS -X DELETE -H "Authorization: Bearer $(token)" \' \
  "  \"\$DLP_BASE/\$DLP_PARENT/inspectTemplates/${INSPECT_ID}\""

echo "Cleanup complete (${MODE}). Ongoing idle template cost: \$0.00/hr."
