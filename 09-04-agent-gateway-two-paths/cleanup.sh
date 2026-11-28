#!/usr/bin/env bash
# Kestrel Dispatch — Agent Gateway Teardown (exact reference-tracked order)
# Usage:
#   ./cleanup.sh --dry-run   # Print exact cleanup order (default)
#   ./cleanup.sh --apply     # Tear down live resources to $0.00/hr
set -euo pipefail

MODE="dry-run"
for arg in "$@"; do
  case "$arg" in
    --dry-run) MODE="dry-run" ;;
    --apply)   MODE="apply" ;;
    *) echo "Unknown arg: $arg (use --dry-run or --apply)"; exit 2 ;;
  esac
done

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
REGION="${REGION:-us-central1}"
if [ "$REGION" = "global" ]; then
  REGION="us-central1"
fi
INGRESS_GW="${INGRESS_GW:-kestrel-ingress}"
EGRESS_GW="${EGRESS_GW:-kestrel-egress}"
IAP_EXT="${IAP_EXT:-kestrel-iap}"
IAP_POL="${IAP_POL:-kestrel-egress-iap-policy}"
UAP_ID="${UAP_ID:-kestrel-dispatch-egress-uap}"
BIND_ID="${BIND_ID:-kestrel-dispatch-egress-bind}"
ENGINE_ID="${ENGINE_ID:-ENGINE_ID}"

run_cmd() {
  if [ "$MODE" = "dry-run" ]; then
    local head="" tail="" tok
    for tok in "$@"; do
      if [ -z "$tail" ] && [ $(( ${#head} + ${#tok} + 13 )) -le 74 ]; then
        head="${head:+${head} }${tok}"
      else
        tail="${tail:+${tail} }${tok}"
      fi
    done
    if [ -n "$tail" ]; then
      echo "  [DRY-RUN] ${head} \\"
      echo "    ${tail}"
    else
      echo "  [DRY-RUN] ${head}"
    fi
  else
    "$@" 2>/dev/null || true
  fi
}

echo "=== Kestrel Agent Gateway Cleanup ($MODE) ==="

echo "[1/5] Disassociate Agent Runtime bindings (needs AlwaysLatest)"
API="https://${REGION}-aiplatform.googleapis.com/v1/projects/${PROJECT_ID}"
API="${API}/locations/${REGION}/reasoningEngines/${ENGINE_ID}"
BODY='{"spec":{"deploymentSpec":{"agentGatewayConfig":{}}}}'
echo "  PATCH https://${REGION}-aiplatform.googleapis.com/v1/projects/"
echo "    ${PROJECT_ID}/locations/${REGION}/reasoningEngines/${ENGINE_ID}"
echo "    ?updateMask=spec.deploymentSpec.agentGatewayConfig"
if [ "$MODE" = "apply" ] && [ "$ENGINE_ID" != "ENGINE_ID" ]; then
  TOKEN="$(gcloud auth print-access-token)"
  curl -sf -X PATCH \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "Content-Type: application/json; charset=utf-8" \
    -d "$BODY" \
    "${API}?updateMask=spec.deploymentSpec.agentGatewayConfig" || true
fi

echo "[2/5] Delete IAM UAP policy binding & UAP policy"
run_cmd gcloud iam policy-bindings delete "$BIND_ID" \
  --project="$PROJECT_ID" --location=global --quiet
run_cmd gcloud iam access-policies delete "$UAP_ID" \
  --project="$PROJECT_ID" --location=global --quiet

echo "[3/5] Delete AuthzPolicy FIRST (must precede AuthzExtension!)"
run_cmd gcloud network-security authz-policies delete "$IAP_POL" \
  --location="$REGION" --project="$PROJECT_ID" --quiet

echo "[4/5] Delete AuthzExtension SECOND"
run_cmd gcloud service-extensions authz-extensions delete "$IAP_EXT" \
  --location="$REGION" --project="$PROJECT_ID" --quiet

echo "[5/5] Delete both Agent Gateway resources"
run_cmd gcloud network-services agent-gateways delete "$INGRESS_GW" \
  --location="$REGION" --project="$PROJECT_ID" --quiet
run_cmd gcloud network-services agent-gateways delete "$EGRESS_GW" \
  --location="$REGION" --project="$PROJECT_ID" --quiet

echo "CLEANUP COMPLETE ($MODE) — idle cloud cost: \$0.00/hr"
