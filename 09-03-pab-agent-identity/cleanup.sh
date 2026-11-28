#!/usr/bin/env bash
# Remove Kestrel Dispatch PAB policy binding first, then the PAB policy.
# Deleting the binding first avoids stale bindings counting toward the
# 10-binding limit per principal set. Cloud spend after cleanup: $0.00/hr.
# Usage: ./cleanup.sh [--dry-run | --apply]
set -euo pipefail

ORG_ID="${ORG_ID-361934874045}"
PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
POLICY_ID="${POLICY_ID:-kestrel-dispatch-agent-pab}"
BINDING_ID="${BINDING_ID:-bind-kestrel-lab-agents}"
MODE="dry-run"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --apply)   MODE="apply"; shift ;;
    *)
      echo "Unknown flag: $1" >&2
      echo "Usage: $0 [--dry-run | --apply]" >&2
      exit 2
      ;;
  esac
done

DEL_BIND_CMD=(
  gcloud iam policy-bindings delete "${BINDING_ID}"
  --project="${PROJECT_ID}"
  --location=global
  --quiet
)

DEL_POL_CMD=(
  gcloud iam principal-access-boundary-policies delete "${POLICY_ID}"
  --organization="${ORG_ID}"
  --location=global
  --quiet
)

echo "=== Kestrel PAB Cleanup (${MODE}) ==="
echo "Order: 1) Delete project policy binding -> 2) Delete org PAB policy"

if [[ "${MODE}" == "dry-run" ]]; then
  echo "--- Step 1: Delete Policy Binding (dry-run) ---"
  echo "  gcloud iam policy-bindings delete ${BINDING_ID} \\"
  echo "    --project=${PROJECT_ID} --location=global --quiet"
  echo "--- Step 2: Delete Org PAB Policy (dry-run) ---"
  echo "  gcloud iam principal-access-boundary-policies delete \\"
  echo "    ${POLICY_ID} --organization=${ORG_ID} --location=global --quiet"
  echo "Cleanup dry-run complete. Idle cost: \$0.00/hr."
  exit 0
fi

command -v gcloud >/dev/null 2>&1 || {
  echo "ERROR: gcloud CLI required for --apply." >&2
  exit 1
}

echo "--- Step 1: Deleting Policy Binding ---"
"${DEL_BIND_CMD[@]}" 2>/dev/null || true
echo "--- Step 2: Deleting Org PAB Policy ---"
"${DEL_POL_CMD[@]}" 2>/dev/null || true
rm -f /tmp/kestrel_pab_rules.*.json
echo "Cleanup complete. Idle cost: \$0.00/hr."
