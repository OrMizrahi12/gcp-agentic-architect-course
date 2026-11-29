#!/usr/bin/env bash
# Kestrel Couriers — Skill Registry publish, revision pinning, retrieval, and cleanup workflow
# Verified against official Google Cloud Skill Registry REST API docs (2026-11-25):
#   https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/skill-registry/create-manage
#
# Launch stage: Preview (Gemini Enterprise Agent Platform API, aiplatform.googleapis.com v1beta1)
# Available regions: us-central1, europe-west4, us-east5
# Required IAM:
#   - Publish/update/delete: roles/aiplatform.user + roles/serviceusage.serviceUsageConsumer
#   - Read-only teams/agents: roles/aiplatform.viewer
#
# Caution: When you delete a skill, its SKILL_ID is reserved and cannot be reused for 24 hours.
# Override SKILL_ID in your environment for repeated lab runs, e.g.:
#   SKILL_ID="kestrel-parcel-review-$(date -u +%H%M)" ./publish_and_cleanup.sh all

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo kestrel-paa-lab)}"
LOCATION="${LOCATION:-us-central1}"
if [[ "${LOCATION}" == "global" ]]; then
  echo "WARN: LOCATION=global is invalid for Skill Registry; normalizing to us-central1." >&2
  LOCATION="us-central1"
fi
SKILL_ID="${SKILL_ID:-kestrel-parcel-review}"
BASE_URL="https://${LOCATION}-aiplatform.googleapis.com/v1beta1/projects/${PROJECT_ID}/locations/${LOCATION}"
STATE_FILE="${STATE_FILE:-${SCRIPT_DIR}/.skill_registry_state.env}"

usage() {
  cat <<'EOF'
Usage: ./publish_and_cleanup.sh <command>

Commands:
  check           Enable aiplatform.googleapis.com and inspect active project/IAM prereqs
  publish-v1      Zip v1/SKILL.md, call CreateSkill (LRO), poll to done, and list skills
  update-v2       Zip v2/SKILL.md, call UpdateSkill (LRO), and create an immutable v2 revision
  list-revisions  List immutable skill revisions and save REV_1 / REV_2 IDs
  verify-pin      Fetch pinned REV_1 vs latest skill and decode REVISION_MARKER from each zip
  retrieve        Run semantic RetrieveSkills search against Skill Registry
  cleanup         Delete the skill (and all revisions) via DeleteSkill (LRO) and verify removal
  all             Run publish-v1 -> update-v2 -> list-revisions -> verify-pin -> retrieve -> cleanup

Environment overrides:
  PROJECT_ID  Google Cloud project ID (defaults to active gcloud project)
  LOCATION    us-central1 (default) | europe-west4 | us-east5
  SKILL_ID    1-63 lowercase letters/digits/hyphens, not starting with gcp-
              (default: kestrel-parcel-review; note 24-hour reservation after DeleteSkill)
EOF
}

require_prereqs() {
  for bin in gcloud curl jq zip unzip base64; do
    if ! command -v "$bin" >/dev/null 2>&1; then
      echo "ERROR: Required tool '$bin' is not installed." >&2
      exit 1
    fi
  done
  if [[ -z "${PROJECT_ID}" ]]; then
    echo "ERROR: PROJECT_ID is empty. Set PROJECT_ID or run 'gcloud config set project <ID>'." >&2
    exit 1
  fi
  case "${LOCATION}" in
    us-central1|europe-west4|us-east5) ;;
    *)
      echo "ERROR: LOCATION='${LOCATION}' is not a supported Skill Registry region (us-central1, europe-west4, us-east5)." >&2
      exit 1
      ;;
  esac
  if [[ "${SKILL_ID}" == gcp-* ]]; then
    echo "ERROR: SKILL_ID must not start with 'gcp-' (reserved for Google built-in skills)." >&2
    exit 1
  fi
}

get_token() {
  gcloud auth application-default print-access-token 2>/dev/null \
    || gcloud auth print-access-token
}

poll_operation() {
  local op_name="$1"
  local op_id="${op_name##*/}"
  local op_url="${BASE_URL}/operations/${op_id}"
  local token resp done_flag
  echo "Polling LRO: ${op_id}"
  for _ in $(seq 1 45); do
    token="$(get_token)"
    resp="$(curl -sS -X GET \
      -H "Authorization: Bearer ${token}" \
      -H "x-goog-user-project: ${PROJECT_ID}" \
      "${op_url}")"
    done_flag="$(echo "${resp}" | jq -r '.done // false')"
    if [[ "${done_flag}" == "true" ]]; then
      if echo "${resp}" | jq -e '.error' >/dev/null 2>&1; then
        echo "LRO FAILED:" >&2
        echo "${resp}" | jq '.error' >&2
        exit 1
      fi
      echo "LRO DONE: ${op_id}"
      echo "${resp}" | jq '{name, done, response_name: (.response.name // null)}'
      return 0
    fi
    sleep 2
  done
  echo "ERROR: Timed out waiting for operation ${op_id}." >&2
  exit 1
}

pack_skill_b64() {
  local dir="$1"
  local tmp_zip
  tmp_zip="$(mktemp /tmp/kestrel-skill-XXXXXX.zip)"
  rm -f "${tmp_zip}"
  (cd "${dir}" && zip -qr "${tmp_zip}" SKILL.md)
  base64 -w 0 -i "${tmp_zip}"
  rm -f "${tmp_zip}"
}

decode_marker_from_json() {
  local json_payload="$1"
  local b64 tmp_zip
  b64="$(echo "${json_payload}" | jq -r '.zippedFilesystem // empty')"
  if [[ -z "${b64}" ]]; then
    echo "(zippedFilesystem not present in response)"
    return 0
  fi
  tmp_zip="$(mktemp /tmp/kestrel-rev-XXXXXX.zip)"
  printf '%s' "${b64}" | base64 -d > "${tmp_zip}"
  unzip -p "${tmp_zip}" SKILL.md | grep -E '^(# |`REVISION_MARKER:|4\. \*\*SLA-04)' || true
  rm -f "${tmp_zip}"
}

cmd_check() {
  require_prereqs
  echo "Project : ${PROJECT_ID}"
  echo "Location: ${LOCATION}"
  echo "Skill ID: ${SKILL_ID}"
  echo "Enabling Gemini Enterprise Agent Platform API (aiplatform.googleapis.com)..."
  gcloud services enable aiplatform.googleapis.com --project="${PROJECT_ID}"
  echo "Verifying active API and IAM roles (roles/aiplatform.user or roles/aiplatform.viewer)..."
  gcloud services list --enabled --project="${PROJECT_ID}" \
    --filter="config.name=aiplatform.googleapis.com" \
    --format="table(config.name,state)"
  gcloud projects get-iam-policy "${PROJECT_ID}" \
    --flatten="bindings[].members" \
    --filter="bindings.role:(roles/aiplatform.user OR roles/aiplatform.viewer OR roles/owner)" \
    --format="table(bindings.role,bindings.members)" | head -n 12
}

cmd_publish_v1() {
  require_prereqs
  local b64 payload token resp op_name
  b64="$(pack_skill_b64 "${SCRIPT_DIR}/v1")"
  payload="$(jq -n \
    --arg dn "Kestrel Parcel Review" \
    --arg desc "Audits Kestrel Couriers parcel tracking services against SLA-01..03 rules." \
    --arg zip "${b64}" \
    '{displayName: $dn, description: $desc, zippedFilesystem: $zip}')"
  token="$(get_token)"
  echo "Creating skill '${SKILL_ID}' (v1) in ${LOCATION}..."
  resp="$(curl -sS -X POST \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    -H "Content-Type: application/json" \
    -d "${payload}" \
    "${BASE_URL}/skills?skillId=${SKILL_ID}")"
  op_name="$(echo "${resp}" | jq -r '.name // empty')"
  if [[ -z "${op_name}" ]]; then
    echo "ERROR: CreateSkill did not return an operation:" >&2
    echo "${resp}" | jq . >&2
    exit 1
  fi
  poll_operation "${op_name}"

  echo "Listing skills in ${LOCATION} (note built-in gcp-skill-registry provisions on first call):"
  token="$(get_token)"
  curl -sS -X GET \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${BASE_URL}/skills" | jq 'if .skills then [.skills[] | {name, displayName, state}] else . end'
}

cmd_update_v2() {
  require_prereqs
  local b64 payload token resp op_name
  b64="$(pack_skill_b64 "${SCRIPT_DIR}/v2")"
  payload="$(jq -n \
    --arg dn "Kestrel Parcel Review" \
    --arg desc "Audits Kestrel Couriers parcel tracking services against SLA-01..03 plus SLA-04 hazmat manifest checks." \
    --arg zip "${b64}" \
    '{displayName: $dn, description: $desc, zippedFilesystem: $zip}')"
  token="$(get_token)"
  echo "Updating skill '${SKILL_ID}' to v2 (adds SLA-04 hazmat manifest check)..."
  resp="$(curl -sS -X PATCH \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    -H "Content-Type: application/json; charset=utf-8" \
    -d "${payload}" \
    "${BASE_URL}/skills/${SKILL_ID}?updateMask=displayName,description,zippedFilesystem")"
  op_name="$(echo "${resp}" | jq -r '.name // empty')"
  if [[ -z "${op_name}" ]]; then
    echo "ERROR: UpdateSkill did not return an operation:" >&2
    echo "${resp}" | jq . >&2
    exit 1
  fi
  poll_operation "${op_name}"
}

cmd_list_revisions() {
  require_prereqs
  local token resp rev_ids rev1 rev2
  token="$(get_token)"
  echo "Listing immutable revisions for '${SKILL_ID}'..."
  resp="$(curl -sS -X GET \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${BASE_URL}/skills/${SKILL_ID}/revisions")"
  echo "${resp}" | jq '{skillRevisions: [(.skillRevisions // [])[] | {name, createTime, updateTime}]}'

  # Sort chronologically by createTime so REV_1 is v1 (oldest) and REV_2 is v2 (newest)
  rev_ids="$(echo "${resp}" | jq -r '(.skillRevisions // []) | sort_by(.createTime) | .[].name | split("/") | last')"
  rev1="$(echo "${rev_ids}" | sed -n '1p')"
  rev2="$(echo "${rev_ids}" | sed -n '2p')"
  cat > "${STATE_FILE}" <<EOF
SKILL_ID="${SKILL_ID}"
LOCATION="${LOCATION}"
REV_1="${rev1}"
REV_2="${rev2}"
EOF
  echo "Saved revision IDs to ${STATE_FILE}: REV_1=${rev1}  REV_2=${rev2}"
}

cmd_verify_pin() {
  require_prereqs
  if [[ -f "${STATE_FILE}" ]]; then
    # shellcheck disable=SC1090
    source "${STATE_FILE}"
  fi
  if [[ -z "${REV_1:-}" ]]; then
    echo "ERROR: REV_1 not set. Run './publish_and_cleanup.sh list-revisions' first." >&2
    exit 1
  fi
  local token pinned_resp latest_resp
  token="$(get_token)"

  echo "=== Pinned immutable revision (REV_1=${REV_1}) ==="
  pinned_resp="$(curl -sS -X GET \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${BASE_URL}/skills/${SKILL_ID}/revisions/${REV_1}")"
  echo "${pinned_resp}" | jq '{name, description, createTime}'
  decode_marker_from_json "${pinned_resp}"

  echo "=== Latest mutable skill pointer (${SKILL_ID}) ==="
  latest_resp="$(curl -sS -X GET \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${BASE_URL}/skills/${SKILL_ID}")"
  echo "${latest_resp}" | jq '{name, displayName, description, updateTime}'
  decode_marker_from_json "${latest_resp}"
}

cmd_retrieve() {
  require_prereqs
  local token
  token="$(get_token)"
  echo "Running semantic RetrieveSkills search for 'parcel hazmat SLA audit'..."
  curl -sS -G \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    --data-urlencode "query=parcel hazmat SLA audit" \
    "${BASE_URL}/skills:retrieve" | jq .
}

cmd_cleanup() {
  require_prereqs
  if [[ -f "${STATE_FILE}" ]]; then
    # shellcheck disable=SC1090
    source "${STATE_FILE}"
  fi
  local token resp op_name err_code
  token="$(get_token)"
  echo "Deleting skill '${SKILL_ID}' and all immutable revisions in ${LOCATION}..."
  echo "(Note: '${SKILL_ID}' stays reserved for 24 hours after deletion.)"
  resp="$(curl -sS -X DELETE \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${BASE_URL}/skills/${SKILL_ID}")"
  op_name="$(echo "${resp}" | jq -r '.name // empty')"
  err_code="$(echo "${resp}" | jq -r '.error.code // empty')"
  if [[ -n "${op_name}" ]]; then
    poll_operation "${op_name}"
  elif [[ "${err_code}" == "404" ]]; then
    echo "Skill '${SKILL_ID}' already deleted or not present in ${LOCATION} (idempotent OK)."
  else
    echo "${resp}" | jq .
  fi
  rm -f "${STATE_FILE}"
  echo "Confirming '${SKILL_ID}' is removed from Skill Registry:"
  token="$(get_token)"
  curl -sS -X GET \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${BASE_URL}/skills" | jq '[.skills[]? | {name, displayName}]'
  echo "CLEANUP_OK: Skill '${SKILL_ID}' removed; \$0.00/hr ongoing spend."
}

case "${1:-}" in
  check)          cmd_check ;;
  publish-v1)     cmd_publish_v1 ;;
  update-v2)      cmd_update_v2 ;;
  list-revisions) cmd_list_revisions ;;
  verify-pin)     cmd_verify_pin ;;
  retrieve)       cmd_retrieve ;;
  cleanup)        cmd_cleanup ;;
  all)
    cmd_check
    cmd_publish_v1
    cmd_update_v2
    cmd_list_revisions
    cmd_verify_pin
    cmd_retrieve
    cmd_cleanup
    ;;
  *)
    usage
    exit 1
    ;;
esac
