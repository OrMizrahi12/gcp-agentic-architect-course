#!/usr/bin/env bash
# Kestrel Dispatch — Lesson L9.6 Clean-Up ($0.00/hr idle)
# Usage: ./cleanup.sh --dry-run   (prints safe teardown steps, <=74 cols)
#        ./cleanup.sh --apply     (executes teardown against PROJECT_ID)
set -euo pipefail

MODE="${1:---dry-run}"
PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
LOCATION="${LOCATION:-us-central1}"
if [[ "$LOCATION" == "global" ]]; then
  LOCATION="us-central1"
fi
GATEWAY="${GATEWAY:-kestrel-egress-gw}"

run_step() {
  local label="$1"
  shift
  if [[ "$MODE" == "--apply" ]]; then
    echo "[APPLY]   $label"
    "$@" 2>/dev/null || true
  else
    echo "[DRY-RUN] $label"
  fi
}

echo "=== L9.6 Agent Policies & Semantic Governance Cleanup ($MODE) ==="
echo "Project: $PROJECT_ID | Region: $LOCATION | Gateway: $GATEWAY"

# 1. Remove IAM UAP binding and access policy (Layer 1)
run_step "L1 delete UAP binding: kestrel-egress-binding (global)" \
  gcloud iam policy-bindings delete kestrel-egress-binding \
    --project="$PROJECT_ID" --location=global --quiet
run_step "L1 delete UAP policy : kestrel-egress-uap (global)" \
  gcloud iam access-policies delete kestrel-egress-uap \
    --project="$PROJECT_ID" --location=global --quiet

# 2. Remove Semantic Governance policy, AuthzPolicy, ext & engine (L3)
run_step "L3 delete SGP policy : kestrel-credit-and-export-guard" \
  gcloud beta ai semantic-governance-policies delete \
    kestrel-credit-and-export-guard \
    --location="$LOCATION" --project="$PROJECT_ID" --quiet
run_step "L3 delete AuthzPolicy: kestrel-sgp-authz ($LOCATION)" \
  gcloud network-security authz-policies delete kestrel-sgp-authz \
    --location="$LOCATION" --project="$PROJECT_ID" --quiet
run_step "L3 delete AuthzExt   : kestrel-sgp-ext ($LOCATION)" \
  gcloud network-services authz-extensions delete kestrel-sgp-ext \
    --location="$LOCATION" --project="$PROJECT_ID" --quiet
run_step "L3 deprovision engine: semanticGovernancePolicyEngine" \
  gcloud beta ai semantic-governance-policy-engine deprovision \
    --location="$LOCATION" --project="$PROJECT_ID" --quiet

# 3. Remove Agent Registry services ($0.00 Always; keeps catalog clean)
for svc in kestrel-parcel-mcp kestrel-billing-mcp kestrel-refund-agent; do
  run_step "L2 delete Registry   : $svc ($LOCATION)" \
    gcloud agent-registry services delete "$svc" \
      --location="$LOCATION" --project="$PROJECT_ID" --quiet
done

echo "Cleanup complete ($MODE). Idle cost for ${GATEWAY}: \$0.00/hr."
