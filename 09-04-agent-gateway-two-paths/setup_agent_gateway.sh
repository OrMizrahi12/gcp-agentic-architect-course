#!/usr/bin/env bash
# Kestrel Dispatch — Agent Gateway Two-Path Setup & Dry-Run -> Enforce
# Usage:
#   ./setup_agent_gateway.sh --dry-run   # Print exact commands (default)
#   ./setup_agent_gateway.sh --apply     # Execute against live project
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
ORG_ID="${ORG_ID:-361934874045}"
PROJ_NUM="${PROJ_NUM:-PROJECT_NUMBER}"

run_cmd() {
  if [ "$MODE" = "dry-run" ]; then
    echo "  [DRY-RUN] $*"
  else
    "$@"
  fi
}

echo "=== Kestrel Agent Gateway Setup ($MODE) ==="
echo "Project: $PROJECT_ID | Region: $REGION"

echo "[1/7] Enable 6 minimum required APIs + runtime/logging APIs"
run_cmd gcloud services enable \
  compute.googleapis.com \
  networksecurity.googleapis.com \
  networkservices.googleapis.com \
  iam.googleapis.com \
  iap.googleapis.com \
  agentregistry.googleapis.com \
  aiplatform.googleapis.com \
  modelarmor.googleapis.com \
  logging.googleapis.com \
  cloudtrace.googleapis.com \
  --project="$PROJECT_ID"

echo "[2/7] Check Org Policy prereq for IAM UAP bindings"
echo "  Note: disable constraints/iam.managed.disableAccessPolicyBindings"

echo "[3/7] Import Path 1 (CLIENT_TO_AGENT) & Path 2 (AGENT_TO_ANYWHERE)"
run_cmd gcloud network-services agent-gateways import "$INGRESS_GW" \
  --source=gateway_client_to_agent.yaml \
  --location="$REGION" --project="$PROJECT_ID"
run_cmd gcloud network-services agent-gateways import "$EGRESS_GW" \
  --source=gateway_agent_to_anywhere.yaml \
  --location="$REGION" --project="$PROJECT_ID"

echo "[4/7] Attach IAP AuthzExtension in DRY_RUN + AuthzPolicy"
run_cmd gcloud service-extensions authz-extensions import "$IAP_EXT" \
  --source=iap_authz_extension_dryrun.yaml \
  --location="$REGION" --project="$PROJECT_ID"
run_cmd gcloud network-security authz-policies import "$IAP_POL" \
  --source=iap_authz_policy.yaml \
  --location="$REGION" --project="$PROJECT_ID"

echo "[5/7] Create & bind IAM UAP (iap.resources.egressViaIAP)"
PRINCIPAL="principal://agents.global.org-${ORG_ID}.system.id.goog"
PRINCIPAL="${PRINCIPAL}/resources/aiplatform/projects/${PROJ_NUM}"
PRINCIPAL="${PRINCIPAL}/locations/${REGION}/reasoningEngines/${ENGINE_ID}"
CEL="(destination.is_registered == true) && "
CEL="${CEL}(destination.agent_registry.mcp_server.name == "
CEL="${CEL}'projects/${PROJECT_ID}/locations/${REGION}/mcpServers/"
CEL="${CEL}kestrel-tracking-mcp')"
RULES="[{\"description\":\"Allow Kestrel tracking MCP\","
RULES="${RULES}\"effect\":\"ALLOW\",\"principals\":[\"${PRINCIPAL}\"],"
RULES="${RULES}\"operation\":{\"permissions\":"
RULES="${RULES}[\"iap.googleapis.com/resources.egressViaIAP\"]},"
RULES="${RULES}\"conditions\":{\"iap.googleapis.com\":"
RULES="${RULES}{\"expression\":\"${CEL}\"}}}]"
run_cmd gcloud iam access-policies create "$UAP_ID" \
  --project="$PROJECT_ID" --location=global \
  --display-name="Kestrel Dispatch egress UAP" \
  --details-rules="$RULES"
TARGET="//cloudresourcemanager.googleapis.com/projects/${PROJECT_ID}"
POL_REF="projects/${PROJECT_ID}/locations/global/accessPolicies/${UAP_ID}"
run_cmd gcloud iam policy-bindings create "$BIND_ID" \
  --project="$PROJECT_ID" --location=global --policy-kind=ACCESS \
  --target-resource="$TARGET" --policy="$POL_REF"

echo "[6/7] Bind both gateways to Agent Runtime (needs AGENT_IDENTITY)"
echo "  Note: requires trafficSplitAlwaysLatest (archives old revisions)."
API="https://${REGION}-aiplatform.googleapis.com/v1/projects/${PROJECT_ID}"
API="${API}/locations/${REGION}/reasoningEngines/${ENGINE_ID}"
GW_BASE="projects/${PROJECT_ID}/locations/${REGION}/agentGateways"
BODY="{\"spec\":{\"deploymentSpec\":{\"agentGatewayConfig\":{"
BODY="${BODY}\"clientToAgentConfig\":"
BODY="${BODY}{\"agentGateway\":\"${GW_BASE}/${INGRESS_GW}\"},"
BODY="${BODY}\"agentToAnywhereConfig\":"
BODY="${BODY}{\"agentGateway\":\"${GW_BASE}/${EGRESS_GW}\"}}}}}"
echo "  PATCH ${API}?updateMask=spec.deploymentSpec.agentGatewayConfig"
if [ "$MODE" = "apply" ]; then
  TOKEN="$(gcloud auth print-access-token)"
  curl -sf -X PATCH \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "Content-Type: application/json; charset=utf-8" \
    -d "$BODY" \
    "${API}?updateMask=spec.deploymentSpec.agentGatewayConfig"
fi

echo "[7/7] Inspect DRY_RUN audit logs, then flip to Active Enforcement"
echo '  Filter: log_id("cloudaudit.googleapis.com/data_access")'
echo '    protoPayload.serviceName="iap.googleapis.com"'
echo '    protoPayload.metadata.dryRun=true'
echo '    protoPayload.authorizationInfo.granted=false'
run_cmd gcloud service-extensions authz-extensions import "$IAP_EXT" \
  --source=iap_authz_extension_enforce.yaml \
  --location="$REGION" --project="$PROJECT_ID"
echo "SETUP PLAN READY ($MODE) — billing: \$0.085 / 15,000 egress calls"
