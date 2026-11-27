#!/usr/bin/env bash
# Broken IAM & deploy script (Bug 3: missing principal://, missing roles,
# single-step secret_env, --allow-unauthenticated, memory:// sessions).
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
PROJ_NUM="${PROJ_NUM:-100100200300}"
REGION="${REGION:-us-central1}"
AGENT_ID="${AGENT_ID:-4096}"
TRUST="agents.global.proj-${PROJ_NUM}.system.id.goog"
RES="resources/aiplatform/projects/${PROJ_NUM}"
SUB="locations/${REGION}/reasoningEngines/${AGENT_ID}"
EFF_ID="${TRUST}/${RES}/${SUB}"

echo "=== Broken IAM & Deploy (DRY-RUN) ==="
# BUG 3A: Missing principal:// prefix on spec.effectiveIdentity!
echo "gcloud projects add-iam-policy-binding ${PROJECT_ID} \\"
echo "  --member=\"${EFF_ID}\" \\"
echo "  --role=\"roles/logging.logWriter\""

# BUG 3B: Missing secretAccessor, aiplatform.user, and cloudtrace.agent!
# BUG 3C: Public Cloud Run service + ephemeral memory:// sessions!
echo "adk deploy cloud_run --project=${PROJECT_ID} --region=${REGION} \\"
echo "  --session_service_uri=memory:// broken \\"
echo "  -- --allow-unauthenticated"
