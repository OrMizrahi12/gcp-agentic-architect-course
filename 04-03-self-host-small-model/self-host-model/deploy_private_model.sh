#!/usr/bin/env bash
# Lesson 4.3: Deploy a small open model (Gemma 4 E4B IT) to a private endpoint
# inside your Google Cloud network, with exam-parity commands for Agent Platform
# Private Service Connect (PSC) and GKE vLLM.
#
# Verified against official Google Cloud docs on 2026-11-26.
# Usage:
#   ./deploy_private_model.sh --dry-run
#   ./deploy_private_model.sh --mode cloud-run
#   ./deploy_private_model.sh --mode vpc-runner --dry-run
#   ./deploy_private_model.sh --mode vertex-psc --dry-run
#   ./deploy_private_model.sh --mode gke --dry-run

set -euo pipefail

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
REGION="${GCP_REGION:-${GOOGLE_CLOUD_LOCATION:-europe-west4}}"
if [[ "${REGION}" == "global" ]]; then
  REGION="europe-west4"
fi
ZONE="${REGION}-a"
SERVICE_NAME="${KESTREL_PRIVATE_SERVICE:-kestrel-gemma4-private}"
VPC_RUNNER="${KESTREL_VPC_RUNNER:-kestrel-vpc-runner}"
VPC_NETWORK="${KESTREL_VPC_NETWORK:-default}"
VPC_SUBNET="${KESTREL_VPC_SUBNET:-default}"

MODEL_ID="google/gemma-4-E4B-it"
VLLM_IMAGE="us-docker.pkg.dev/vertex-ai/vertex-vision-model-garden-dockers/pytorch-vllm-serve:gemma4"

MODE="cloud-run"
DRY_RUN=false

usage() {
  cat <<'EOF'
Usage: ./deploy_private_model.sh [OPTIONS]

Options:
  --mode <cloud-run|vpc-runner|vertex-psc|gke>  Target path (default: cloud-run)
  --project <PROJECT_ID>                        GCP project (default: kestrel-paa-lab)
  --region <REGION>                             GCP region (default: europe-west4)
  --service <NAME>                              Cloud Run service name
  --dry-run                                     Print commands without executing
  -h, --help                                    Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="${2:?missing mode}"; shift 2 ;;
    --mode=*) MODE="${1#*=}"; shift ;;
    --project) PROJECT_ID="${2:?missing project}"; shift 2 ;;
    --region) REGION="${2:?missing region}"; ZONE="${REGION}-a"; shift 2 ;;
    --service) SERVICE_NAME="${2:?missing service}"; shift 2 ;;
    --dry-run) DRY_RUN=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

run_cmd() {
  echo "+ $*"
  if [[ "$DRY_RUN" == "false" ]]; then
    "$@"
  fi
}

deploy_cloud_run_internal() {
  echo "========================================================================"
  echo "Option B: Cloud Run Internal GPU (Scale-to-Zero, Private VPC + IAM)"
  echo "Project : ${PROJECT_ID} | Region: ${REGION} | Service: ${SERVICE_NAME}"
  echo "Model   : ${MODEL_ID} (ungated open weights, 4B effective params)"
  echo "GPU     : 1x nvidia-l4 (24GB VRAM, no zonal redundancy, \$0.67/hr GPU)"
  echo "Idle    : \$0.00/hr (scales to zero) | Auto-quota: 3 L4 GPUs/region"
  echo "========================================================================"

  run_cmd gcloud services enable run.googleapis.com compute.googleapis.com \
    --project="${PROJECT_ID}"

  # Keep Cloud Run --concurrency equal to vLLM --max-num-seqs (8) so Cloud Run
  # scales out instead of queuing requests inside vLLM.
  local vllm_args=(
    "serve"
    "${MODEL_ID}"
    "--enable-chunked-prefill"
    "--enable-prefix-caching"
    "--generation-config=auto"
    "--enable-auto-tool-choice"
    "--tool-call-parser=gemma4"
    "--reasoning-parser=gemma4"
    "--dtype=bfloat16"
    "--enforce-eager"
    "--max-num-seqs=8"
    "--gpu-memory-utilization=0.90"
    "--tensor-parallel-size=1"
    "--port=8080"
    "--host=0.0.0.0"
  )
  local joined_args
  joined_args="$(IFS=','; echo "${vllm_args[*]}")"

  run_cmd gcloud beta run deploy "${SERVICE_NAME}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --image="${VLLM_IMAGE}" \
    --execution-environment=gen2 \
    --ingress=internal \
    --no-allow-unauthenticated \
    --cpu=8 \
    --memory=32Gi \
    --gpu=1 \
    --gpu-type=nvidia-l4 \
    --no-gpu-zonal-redundancy \
    --no-cpu-throttling \
    --concurrency=8 \
    --max-instances=1 \
    --timeout=600 \
    --port=8080 \
    --startup-probe="tcpSocket.port=8080,initialDelaySeconds=60,timeoutSeconds=240,failureThreshold=3,periodSeconds=240" \
    --command="vllm" \
    --args="${joined_args}"

  echo "[NOTE] Service accepts ONLY internal VPC traffic + valid IAM OIDC token."
  echo "[NOTE] Run ./cleanup.sh --apply immediately after testing!"
}

deploy_vpc_runner() {
  echo "========================================================================"
  echo "VPC Client Runner: e2-micro VM inside ${VPC_NETWORK}/${VPC_SUBNET}"
  echo "Enables Private Google Access + grants roles/run.invoker for IAM calls"
  echo "========================================================================"

  run_cmd gcloud compute networks subnets update "${VPC_SUBNET}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --enable-private-ip-google-access

  run_cmd gcloud compute instances create "${VPC_RUNNER}" \
    --project="${PROJECT_ID}" \
    --zone="${ZONE}" \
    --machine-type=e2-micro \
    --subnet="${VPC_SUBNET}" \
    --scopes=cloud-platform \
    --metadata="enable-oslogin=TRUE"

  local sa_suffix="developer.gserviceaccount.com"
  if [[ "$DRY_RUN" == "false" ]]; then
    local proj_num
    proj_num="$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')"
    run_cmd gcloud run services add-iam-policy-binding "${SERVICE_NAME}" \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --member="serviceAccount:${proj_num}-compute@${sa_suffix}" \
      --role="roles/run.invoker"
    echo "[WAIT] Verifying SSH readiness on ${VPC_RUNNER}..."
    for _ in $(seq 1 20); do
      if gcloud compute ssh "${VPC_RUNNER}" \
        --project="${PROJECT_ID}" --zone="${ZONE}" --quiet \
        --command="true" >/dev/null 2>&1; then
        echo "[OK] ${VPC_RUNNER} SSH ready inside VPC."
        break
      fi
      sleep 3
    done
  else
    echo "+ gcloud run services add-iam-policy-binding ${SERVICE_NAME} --project=${PROJECT_ID} --region=${REGION} --member=serviceAccount:<PROJECT_NUMBER>-compute@${sa_suffix} --role=roles/run.invoker"
  fi

  echo "[NOTE] Copy kestrel_private_agent.py via gcloud compute scp and run inside"
  echo "       the VPC so traffic hits --ingress=internal privately over Google."
}

deploy_vertex_psc_reference() {
  echo "========================================================================"
  echo "Option A (Exam Parity): Agent Platform Dedicated Private Endpoint (PSC)"
  echo "WARNING: Model Garden one-click --use-dedicated-endpoint is PUBLIC and"
  echo "         does NOT support VPC Service Controls! Use PSC instead."
  echo "Cost   : g2-standard-4 (1x L4) = \$0.81293/hr (~\$593/mo 24/7 idle!)"
  echo "========================================================================"

  cat <<EOF
# Step 1: Create Dedicated Private Endpoint with Private Service Connect (REST)
# NOTE: projectAllowlist is IMMUTABLE and MUST include ${PROJECT_ID}.
cat > /tmp/psc-endpoint.json <<'JSON'
{
  "displayName": "kestrel-gemma4-psc-endpoint",
  "privateServiceConnectConfig": {
    "enablePrivateServiceConnect": true,
    "projectAllowlist": ["${PROJECT_ID}"]
  }
}
JSON

curl -X POST \\
  -H "Authorization: Bearer \$(gcloud auth print-access-token)" \\
  -H "Content-Type: application/json" \\
  -d @/tmp/psc-endpoint.json \\
  "https://${REGION}-aiplatform.googleapis.com/v1/projects/${PROJECT_ID}/locations/${REGION}/endpoints"

# Step 2: Upload/register open model with prebuilt vLLM container, then deploy:
gcloud ai endpoints deploy-model "\${ENDPOINT_ID}" \\
  --project="${PROJECT_ID}" \\
  --region="${REGION}" \\
  --model="\${MODEL_RESOURCE_ID}" \\
  --display-name="gemma4-e4b-private" \\
  --machine-type="g2-standard-8" \\
  --accelerator="type=nvidia-l4,count=1" \\
  --min-replica-count=1 \\
  --max-replica-count=1

# Step 3: Inspect Google-managed serviceAttachment URI & bind PSC forwarding rule:
SVC_ATT=\$(gcloud ai endpoints describe "\${ENDPOINT_ID}" \\
  --project="${PROJECT_ID}" --region="${REGION}" \\
  --format="value(deployedModels[0].privateEndpoints.serviceAttachment)")

gcloud compute addresses create kestrel-psc-ip \\
  --project="${PROJECT_ID}" --region="${REGION}" --subnet="${VPC_SUBNET}"

gcloud compute forwarding-rules create kestrel-psc-fr \\
  --project="${PROJECT_ID}" --region="${REGION}" \\
  --network="${VPC_NETWORK}" --address=kestrel-psc-ip \\
  --target-service-attachment="\${SVC_ATT}"

# Step 4 (Optional TLS): Private DNS zone *.prediction.p.vertexai.goog -> IP
# Call from inside VPC with OAuth2 access token (no static API keys!).
# Contrast: Model Garden one-click CLI (dedicated PUBLIC endpoint - NO VPC-SC):
#   gcloud ai model-garden models deploy \\
#     --model=google/gemma3@gemma-3-4b-it --region=${REGION} \\
#     --machine-type=g2-standard-8 --accelerator-type=NVIDIA_L4 \\
#     --accelerator-count=1 --use-dedicated-endpoint --accept-eula
EOF

  if [[ "$DRY_RUN" == "false" ]]; then
    echo "[INFO] vertex-psc mode prints verified reference commands to avoid"
    echo "       unintended 24/7 \$593+/mo GPU spend. Follow Steps 1-4 manually"
    echo "       when sustained traffic justifies dedicated PSC endpoints."
  fi
}

deploy_gke_reference() {
  echo "========================================================================"
  echo "Option C (Exam Parity): GKE Autopilot / Standard with vLLM GPU"
  echo "Choose GKE for multi-GPU tensor parallelism (>1 GPU/instance), H100/B200"
  echo "or TPUs, custom sidecars/network policies, or sustained CUD workloads."
  echo "========================================================================"

  cat <<EOF
# 1. Create a private GKE Autopilot cluster (or Standard GPU node pool):
gcloud container clusters create-auto kestrel-inference-gke \\
  --project="${PROJECT_ID}" --region="${REGION}" \\
  --enable-private-nodes --network="${VPC_NETWORK}" --subnetwork="${VPC_SUBNET}"

# 2. Deploy prebuilt vLLM container (${VLLM_IMAGE})
#    requesting nvidia.com/gpu: 1 (or >1 for tensor-parallel multi-GPU) with
#    nodeSelector cloud.google.com/gke-accelerator: nvidia-l4 and an internal
#    ClusterIP / Internal Load Balancer Service (zero public IP).
#    Tip: Use GKE Inference Quickstart for production-tuned manifests.
EOF
}

case "$MODE" in
  cloud-run) deploy_cloud_run_internal ;;
  vpc-runner) deploy_vpc_runner ;;
  vertex-psc) deploy_vertex_psc_reference ;;
  gke) deploy_gke_reference ;;
  *)
    echo "Unsupported mode: ${MODE}" >&2
    usage >&2
    exit 2
    ;;
esac
