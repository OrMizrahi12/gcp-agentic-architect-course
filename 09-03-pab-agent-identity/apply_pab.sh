#!/usr/bin/env bash
# Apply Kestrel Dispatch PAB policy and project-wide agent binding.
# Verified live against Google Cloud IAM v3 docs (2026-11-26).
# Usage: ./apply_pab.sh [--dry-run | --apply] [--with-cel]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
POLICY_FILE="${POLICY_FILE:-$SCRIPT_DIR/pab_policy.json}"

ORG_ID="${ORG_ID-361934874045}"
PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
PROJ_NUM="${PROJ_NUM:-100100200300}"
POLICY_ID="${POLICY_ID:-kestrel-dispatch-agent-pab}"
BINDING_ID="${BINDING_ID:-bind-kestrel-lab-agents}"

MODE="dry-run"
WITH_CEL="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --apply)   MODE="apply"; shift ;;
    --with-cel) WITH_CEL="true"; shift ;;
    *)
      echo "Unknown flag: $1" >&2
      echo "Usage: $0 [--dry-run | --apply] [--with-cel]" >&2
      exit 2
      ;;
  esac
done

# Preflight 1: PAB strictly requires a Google Cloud Organization.
if [[ -z "${ORG_ID}" || ! "${ORG_ID}" =~ ^[0-9]+$ ]]; then
  echo "ERROR: PAB requires a Google Cloud Organization (ORG_ID)." >&2
  echo "Agent Identity works orgless (proj-NUM), but PAB policies" >&2
  echo "must live under organizations/ORG_ID/locations/global/." >&2
  exit 1
fi

if [[ ! -f "${POLICY_FILE}" ]]; then
  echo "ERROR: Policy file not found: ${POLICY_FILE}" >&2
  exit 1
fi

RULES_TMP="$(mktemp /tmp/kestrel_pab_rules.XXXXXX.json)"
trap 'rm -f "${RULES_TMP}"' EXIT

# Extract details.rules, enforcementVersion, and displayName via stdlib.
META="$(python3 - "${POLICY_FILE}" "${RULES_TMP}" <<'PY'
import json, sys
from pathlib import Path

src = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
details = src.get("details") or {}
rules = details.get("rules") or []
ver = str(details.get("enforcementVersion", "4"))
disp = str(src.get("displayName", "Kestrel Dispatch Agent Boundary"))
if not rules:
    raise SystemExit("pab_policy.json must contain details.rules")
for r in rules:
    if r.get("effect") != "ALLOW":
        raise SystemExit("PAB rule effect must be ALLOW")
Path(sys.argv[2]).write_text(json.dumps(rules, indent=2), encoding="utf-8")
print(f"{ver}|{disp}")
PY
)"

ENF_VER="${META%%|*}"
DISPLAY_NAME="${META#*|}"

TRUST="agents.global.org-${ORG_ID}.system.id.goog"
TARGET_PSET="//${TRUST}/attribute.container/projects/${PROJ_NUM}"
POL_BASE="organizations/${ORG_ID}/locations/global"
POLICY_NAME="${POL_BASE}/principalAccessBoundaryPolicies/${POLICY_ID}"
CEL_EXPR="principal.type == 'iam.googleapis.com/AgentPoolIdentity'"

echo "=== Kestrel PAB Apply (${MODE}) ==="
echo "Org ID      : ${ORG_ID} (preflight OK)"
echo "Project     : ${PROJECT_ID} (${PROJ_NUM})"
echo "Policy ID   : ${POLICY_ID} (enforcementVersion=${ENF_VER})"
echo "Binding ID  : ${BINDING_ID} (parent: --project=${PROJECT_ID})"
echo "Org roles : principalAccessBoundaryAdmin, principalAccessBoundaryUser"
echo "Proj roles: projectIamAdmin, iam.operationViewer"

CREATE_CMD=(
  gcloud iam principal-access-boundary-policies create "${POLICY_ID}"
  --organization="${ORG_ID}"
  --location=global
  --display-name="${DISPLAY_NAME}"
  --details-rules="${RULES_TMP}"
  --details-enforcement-version="${ENF_VER}"
)

BIND_CMD=(
  gcloud iam policy-bindings create "${BINDING_ID}"
  --project="${PROJECT_ID}"
  --location=global
  --policy="${POLICY_NAME}"
  --target-principal-set="${TARGET_PSET}"
  --policy-kind=principal-access-boundary
  --display-name="Bind Kestrel Lab Agents"
)

if [[ "${WITH_CEL}" == "true" ]]; then
  BIND_CMD+=(
    --condition-title="Agent identities only"
    --condition-expression="${CEL_EXPR}"
  )
fi

if [[ "${MODE}" == "dry-run" ]]; then
  echo "--- Step 1: Create Org-level PAB Policy (dry-run) ---"
  echo "  gcloud iam principal-access-boundary-policies create \\"
  echo "    ${POLICY_ID} --organization=${ORG_ID} --location=global \\"
  echo "    --display-name=\"${DISPLAY_NAME}\" \\"
  echo "    --details-rules=${RULES_TMP} \\"
  echo "    --details-enforcement-version=${ENF_VER}"
  echo "--- Step 2: Bind Project Agent PrincipalSet (dry-run) ---"
  echo "  gcloud iam policy-bindings create ${BINDING_ID} \\"
  echo "    --project=${PROJECT_ID} --location=global \\"
  echo "    --policy=${POLICY_NAME} \\"
  echo "    --target-principal-set=${TARGET_PSET} \\"
  echo "    --policy-kind=principal-access-boundary \\"
  echo "    --display-name=\"Bind Kestrel Lab Agents\""
  if [[ "${WITH_CEL}" == "true" ]]; then
    echo "    --condition-title=\"Agent identities only\" \\"
    echo "    --condition-expression=\"${CEL_EXPR}\""
  fi
  echo "Dry-run complete. Cloud spend: \$0.00/hr idle."
  exit 0
fi

command -v gcloud >/dev/null 2>&1 || {
  echo "ERROR: gcloud CLI required for --apply." >&2
  exit 1
}

echo "--- Step 1: Creating Org-level PAB Policy ---"
"${CREATE_CMD[@]}"
echo "--- Step 2: Binding Project Agent PrincipalSet ---"
"${BIND_CMD[@]}"
echo "Applied PAB policy and binding. Cloud spend: \$0.00/hr idle."
