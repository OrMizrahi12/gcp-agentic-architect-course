#!/usr/bin/env bash
# Kestrel Dispatch: Create SDP templates & attach to Model Armor.
# Default mode is --dry-run ($0.00). Pass --apply to execute live.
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
PROJECT_NUMBER="${PROJECT_NUMBER:-PROJECT_NUMBER}"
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
INSPECT_PATH="${DLP_PARENT}/inspectTemplates/${INSPECT_ID}"
DEID_PATH="${DLP_PARENT}/deidentifyTemplates/${DEID_ID}"
MA_SA="service-${PROJECT_NUMBER}@gcp-sa-modelarmor.iam.gserviceaccount.com"

run_cmd() {
  if [[ "$MODE" == "dry-run" ]]; then
    printf '[dry-run] %s\n' "$*"
  else
    eval "$@"
  fi
}

echo "=== Kestrel SDP + Model Armor Setup (${MODE}, ${LOCATION}) ==="

# 1. Enable Cloud DLP (SDP) and Model Armor APIs.
run_cmd "gcloud services enable dlp.googleapis.com \
modelarmor.googleapis.com --project=${PROJECT_ID}"

# 2. Create regional SDP Inspect Template in LOCATION.
run_cmd "curl -sS -X POST \
-H \"Authorization: Bearer \$(gcloud auth print-access-token)\" \
-H \"Content-Type: application/json\" \
-d @inspect_template.json \
\"${DLP_BASE}/${DLP_PARENT}/inspectTemplates\""

# 3. Create regional SDP De-identify Template in the SAME LOCATION.
run_cmd "curl -sS -X POST \
-H \"Authorization: Bearer \$(gcloud auth print-access-token)\" \
-H \"Content-Type: application/json\" \
-d @deidentify_template.json \
\"${DLP_BASE}/${DLP_PARENT}/deidentifyTemplates\""

# 4. Cross-project IAM: grant Model Armor P4SA DLP User + DLP Reader
#    (same-project uses Google-managed roles/modelarmor.serviceAgent).
run_cmd "gcloud projects add-iam-policy-binding ${SDP_PROJECT_ID} \
--member=serviceAccount:${MA_SA} --role=roles/dlp.user"
run_cmd "gcloud projects add-iam-policy-binding ${SDP_PROJECT_ID} \
--member=serviceAccount:${MA_SA} --role=roles/dlp.reader"

# 5. Point gcloud to regional Model Armor endpoint & attach both templates.
run_cmd "gcloud config set api_endpoint_overrides/modelarmor ${REG_EP}"
run_cmd "gcloud model-armor templates create ${MA_TEMPLATE_ID} \
--project=${PROJECT_ID} --location=${LOCATION} \
--advanced-config-inspect-template=${INSPECT_PATH} \
--advanced-config-deidentify-template=${DEID_PATH} \
--pi-and-jailbreak-filter-settings-enforcement=enabled \
--malicious-uri-filter-settings-enforcement=enabled"

echo "Done (${MODE}). Templates cost \$0.00/hr idle; run cleanup.sh next."
