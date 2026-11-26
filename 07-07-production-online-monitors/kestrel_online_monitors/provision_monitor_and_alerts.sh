#!/usr/bin/env bash
# Idempotent provisioning workflow for Lesson 7.7:
# OnlineEvaluator monitors (REST v1beta1), Cloud Monitoring quality alerts,
# and least-privilege IAM separation of duties for Kestrel Dispatch.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
REGION="${REGION:-us-central1}"
QA_ADMIN="${QA_ADMIN:-group:qa-obs-admins@superpositionacademy.com}"
DEV_VIEWER="${DEV_VIEWER:-group:dispatch-devs@superpositionacademy.com}"
ROLE_ID="kestrelOnlineMonitorAdmin"
STEP="all"
DRY_RUN=1

while [[ $# -gt 0 ]]; do
  case "$1" in
    --step)    STEP="${2:-all}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --apply)   DRY_RUN=0; shift ;;
    -h|--help)
      echo "Usage: ./provision_monitor_and_alerts.sh \\"
      echo "  --step create-monitor|create-alert|bind-iam|verify|cleanup|all"
      echo "  [--dry-run | --apply]"
      exit 0 ;;
    *)
      echo "Unknown arg: $1" >&2
      exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
MON_CFG="${SCRIPT_DIR}/monitor_config.json"
ALERT_CFG="${SCRIPT_DIR}/alert_policy.json"
API="https://${REGION}-aiplatform.googleapis.com/v1beta1"
PARENT="projects/${PROJECT_ID}/locations/${REGION}"

mode_label() { [[ "$DRY_RUN" -eq 1 ]] && echo "DRY-RUN" || echo "APPLY"; }

create_monitor() {
  echo "=== Step: create-monitor ($(mode_label)) ==="
  for KEY in baseline_monitor escalated_monitor; do
    NAME="$(python3 -c "import json; d=json.load(open('${MON_CFG}')); print(d['${KEY}']['displayName'])")"
    PCT="$(python3 -c "import json; d=json.load(open('${MON_CFG}')); print(d['${KEY}']['config']['randomSampling']['percentage'])")"
    CAP="$(python3 -c "import json; d=json.load(open('${MON_CFG}')); print(d['${KEY}']['config']['maxEvaluatedSamplesPerRun'])")"
    echo "  Monitor : ${NAME} (${PCT}%, cap=${CAP}/run)"
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "  [DRY-RUN] POST ${API}/"
      echo "            ${PARENT}/onlineEvaluators"
      echo "            body = monitor_config.json -> .${KEY}"
    else
      TOKEN="$(gcloud auth print-access-token)"
      PAYLOAD="$(python3 -c "import json; print(json.dumps(json.load(open('${MON_CFG}'))['${KEY}']))")"
      curl -sS -X POST "${API}/${PARENT}/onlineEvaluators" \
        -H "Authorization: Bearer ${TOKEN}" \
        -H "Content-Type: application/json" \
        -d "${PAYLOAD}"
      echo ""
    fi
  done
  echo "  Note: First monitor may briefly report Failed while P4SA propagates."
}

create_alert() {
  echo "=== Step: create-alert ($(mode_label)) ==="
  echo "  Metric  : aiplatform.googleapis.com/online_evaluator/scores"
  echo "  Rule    : rolling 1h ALIGN_MEAN < 0.85 for 2 consecutive windows"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "  [DRY-RUN] gcloud monitoring policies create \\"
    echo "    --project=${PROJECT_ID} --policy-from-file=alert_policy.json"
  else
    gcloud monitoring policies create \
      --project="${PROJECT_ID}" \
      --policy-from-file="${ALERT_CFG}"
  fi
}

bind_iam() {
  echo "=== Step: bind-iam ($(mode_label)) ==="
  PERMS="aiplatform.onlineEvaluators.create,"
  PERMS+="aiplatform.onlineEvaluators.get,"
  PERMS+="aiplatform.onlineEvaluators.list,"
  PERMS+="aiplatform.onlineEvaluators.update,"
  PERMS+="aiplatform.onlineEvaluators.delete"
  CUSTOM_ROLE="projects/${PROJECT_ID}/roles/${ROLE_ID}"

  echo "  1) Least-privilege Custom Role for OnlineEvaluator lifecycle:"
  echo "     ${CUSTOM_ROLE}"
  echo "  2) Platform/QA Admins (${QA_ADMIN}):"
  echo "     + ${ROLE_ID} + roles/monitoring.alertPolicyEditor"
  echo "  3) App Devs / Viewers (${DEV_VIEWER}):"
  echo "     + roles/aiplatform.viewer + roles/monitoring.viewer ONLY"
  echo "     (NO roles/aiplatform.user -> blocks P4SA cross-agent attach!)"

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "  [DRY-RUN] gcloud iam roles create ${ROLE_ID} \\"
    echo "    --project=${PROJECT_ID} \\"
    echo "    --permissions=aiplatform.onlineEvaluators.{create,get,list,upd,del}"
    echo "  [DRY-RUN] gcloud projects add-iam-policy-binding ${PROJECT_ID} \\"
    echo "    --member=${QA_ADMIN} \\"
    echo "    --role=${CUSTOM_ROLE}"
    echo "  [DRY-RUN] gcloud projects add-iam-policy-binding ${PROJECT_ID} \\"
    echo "    --member=${QA_ADMIN} \\"
    echo "    --role=roles/monitoring.alertPolicyEditor"
    echo "  [DRY-RUN] gcloud projects add-iam-policy-binding ${PROJECT_ID} \\"
    echo "    --member=${DEV_VIEWER} \\"
    echo "    --role=roles/aiplatform.viewer"
    echo "  [DRY-RUN] gcloud projects add-iam-policy-binding ${PROJECT_ID} \\"
    echo "    --member=${DEV_VIEWER} \\"
    echo "    --role=roles/monitoring.viewer"
  else
    gcloud iam roles describe "${ROLE_ID}" --project="${PROJECT_ID}" \
      >/dev/null 2>&1 || \
      gcloud iam roles create "${ROLE_ID}" --project="${PROJECT_ID}" \
        --title="Kestrel Online Monitor Admin" \
        --stage="GA" --permissions="${PERMS}"
    gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
      --member="${QA_ADMIN}" --role="${CUSTOM_ROLE}" >/dev/null
    gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
      --member="${QA_ADMIN}" \
      --role="roles/monitoring.alertPolicyEditor" >/dev/null
    gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
      --member="${DEV_VIEWER}" --role="roles/aiplatform.viewer" >/dev/null
    gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
      --member="${DEV_VIEWER}" --role="roles/monitoring.viewer" >/dev/null
  fi
}

verify_all() {
  echo "=== Step: verify ($(mode_label)) ==="
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "  [DRY-RUN] GET ${API}/"
    echo "            ${PARENT}/onlineEvaluators"
    echo "  [DRY-RUN] gcloud monitoring policies list --project=${PROJECT_ID}"
    echo "  [DRY-RUN] gcloud projects get-iam-policy ${PROJECT_ID}"
  else
    TOKEN="$(gcloud auth print-access-token)"
    curl -sS -H "Authorization: Bearer ${TOKEN}" \
      "${API}/${PARENT}/onlineEvaluators"
    gcloud monitoring policies list --project="${PROJECT_ID}" \
      --filter='displayName:"Kestrel Dispatch"'
    gcloud projects get-iam-policy "${PROJECT_ID}" \
      --flatten="bindings[].members" \
      --filter="bindings.role:(onlineMonitor OR alertPolicy OR aiplatform)" \
      --format="table(bindings.role,bindings.members)"
  fi
}

case "$STEP" in
  create-monitor) create_monitor ;;
  create-alert)   create_alert ;;
  bind-iam)       bind_iam ;;
  verify)         verify_all ;;
  cleanup)
    if [[ "$DRY_RUN" -eq 1 ]]; then
      "${SCRIPT_DIR}/cleanup.sh" --dry-run
    else
      "${SCRIPT_DIR}/cleanup.sh" --apply
    fi ;;
  all)
    create_monitor
    echo ""
    create_alert
    echo ""
    bind_iam
    echo ""
    verify_all ;;
  *)
    echo "Invalid --step: ${STEP}" >&2
    exit 2 ;;
esac
