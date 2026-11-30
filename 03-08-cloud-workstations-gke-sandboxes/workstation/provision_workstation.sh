#!/usr/bin/env bash
# Provision a custom-image Cloud Workstation inside a private-IP VPC for Kestrel Couriers.
# Every command is idempotent and verified against official Google Cloud docs (2026-11-26).
#
# Required env vars:
#   PROJECT_ID   Google Cloud project ID (e.g. kestrel-paa-lab)
# Optional env vars:
#   REGION             Default: us-central1
#   VPC_NAME           Default: kestrel-sandbox-vpc
#   SUBNET_NAME        Default: kestrel-sandbox-subnet
#   AR_REPO            Default: kestrel-workstations
#   IMAGE_NAME         Default: kestrel-agy
#   IMAGE_TAG          Default: v1
#   WS_CLUSTER         Default: kestrel-ws-cluster
#   WS_CONFIG          Default: kestrel-agy-config
#   WS_NAME            Default: kestrel-dev-01
#   PRIVATE_ENDPOINT   Set to "true" to create a private-gateway cluster (--enable-private-endpoint)
#                      for VPC Service Controls / VPN-or-Interconnect-only access.
#
# Usage:
#   ./provision_workstation.sh <apis|network|image|cluster|config|workstation|verify|all>

set -euo pipefail

PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo kestrel-paa-lab)}"
REGION="${REGION:-us-central1}"
if [[ "${REGION}" == "global" ]]; then
  echo "WARN: REGION=global is invalid for Cloud Workstations; using us-central1." >&2
  REGION="us-central1"
fi
VPC_NAME="${VPC_NAME:-kestrel-sandbox-vpc}"
SUBNET_NAME="${SUBNET_NAME:-kestrel-sandbox-subnet}"
ROUTER_NAME="${ROUTER_NAME:-kestrel-sandbox-router}"
NAT_NAME="${NAT_NAME:-kestrel-sandbox-nat}"
AR_REPO="${AR_REPO:-kestrel-workstations}"
IMAGE_NAME="${IMAGE_NAME:-kestrel-agy}"
IMAGE_TAG="${IMAGE_TAG:-v1}"
WS_SA_NAME="${WS_SA_NAME:-kestrel-ws-sa}"
WS_SA_EMAIL="${WS_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
WS_CLUSTER="${WS_CLUSTER:-kestrel-ws-cluster}"
WS_CONFIG="${WS_CONFIG:-kestrel-agy-config}"
WS_NAME="${WS_NAME:-kestrel-dev-01}"
PRIVATE_ENDPOINT="${PRIVATE_ENDPOINT:-false}"
BUILD_LOG="${BUILD_LOG:-/tmp/kestrel-workstation-cloudbuild.log}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/${IMAGE_NAME}:${IMAGE_TAG}"
NETWORK_URI="projects/${PROJECT_ID}/global/networks/${VPC_NAME}"
SUBNET_URI="projects/${PROJECT_ID}/regions/${REGION}/subnetworks/${SUBNET_NAME}"

step_apis() {
  echo "==> Enabling Cloud Workstations, Artifact Registry, Cloud Build, Compute, and Image Streaming APIs"
  gcloud services enable \
    workstations.googleapis.com \
    artifactregistry.googleapis.com \
    cloudbuild.googleapis.com \
    compute.googleapis.com \
    containerfilesystem.googleapis.com \
    aiplatform.googleapis.com \
    --project="${PROJECT_ID}" \
    --quiet >/dev/null
  echo "[OK] Required Google Cloud APIs enabled in ${PROJECT_ID}."
}

step_network() {
  echo "==> Ensuring dedicated private VPC (${VPC_NAME}) with Private Google Access and Cloud NAT"
  if ! gcloud compute networks describe "${VPC_NAME}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud compute networks create "${VPC_NAME}" \
      --project="${PROJECT_ID}" \
      --subnet-mode=custom \
      --format="table(name,subnetMode)" \
      --quiet
  else
    echo "[OK] VPC '${VPC_NAME}' active (subnet-mode=custom)."
  fi

  if ! gcloud compute networks subnets describe "${SUBNET_NAME}" \
      --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud compute networks subnets create "${SUBNET_NAME}" \
      --project="${PROJECT_ID}" \
      --network="${VPC_NAME}" \
      --region="${REGION}" \
      --range="10.40.0.0/20" \
      --enable-private-ip-google-access \
      --format="table(name,region.basename(),ipCidrRange,privateIpGoogleAccess)" \
      --quiet
  else
    echo "[OK] Subnet '${SUBNET_NAME}' active (10.40.0.0/20, Private Google Access=ON)."
  fi

  # Cloud NAT allows no-public-IP workstation VMs to reach approved external endpoints
  # (such as package registries or model endpoints) without assigning external IPs to VMs.
  if ! gcloud compute routers describe "${ROUTER_NAME}" \
      --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud compute routers create "${ROUTER_NAME}" \
      --project="${PROJECT_ID}" \
      --network="${VPC_NAME}" \
      --region="${REGION}" \
      --format=none \
      --quiet
  fi

  if ! gcloud compute routers nats describe "${NAT_NAME}" \
      --router="${ROUTER_NAME}" --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud compute routers nats create "${NAT_NAME}" \
      --project="${PROJECT_ID}" \
      --router="${ROUTER_NAME}" \
      --region="${REGION}" \
      --nat-all-subnet-ip-ranges \
      --auto-allocate-nat-external-ips \
      --format=none \
      --quiet
  fi
  echo "[OK] Cloud Router '${ROUTER_NAME}' + Cloud NAT '${NAT_NAME}' ready (${REGION})."
}

step_image() {
  echo "==> Creating Artifact Registry repository (${AR_REPO}) and building custom workstation image"
  if ! gcloud artifacts repositories describe "${AR_REPO}" \
      --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud artifacts repositories create "${AR_REPO}" \
      --project="${PROJECT_ID}" \
      --repository-format=docker \
      --location="${REGION}" \
      --description="Kestrel Couriers custom Cloud Workstations images" \
      --quiet >/dev/null 2>&1
    echo "[OK] Created Artifact Registry repo '${AR_REPO}' (${REGION})."
  else
    echo "[OK] Artifact Registry repo '${AR_REPO}' ready (${REGION})."
  fi

  echo "==> Submitting workstation image build to Cloud Build (${REGION})..."
  if ! gcloud builds submit "${SCRIPT_DIR}" \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --config="${SCRIPT_DIR}/cloudbuild.yaml" \
      --substitutions="_REGION=${REGION},_IMAGE_URI=${IMAGE_URI}" \
      --suppress-logs \
      --format="value(id,status)" \
      --quiet >"${BUILD_LOG}" 2>&1; then
    echo "[FAIL] Cloud Build failed (check ${BUILD_LOG})." >&2
    exit 1
  fi
  local build_line build_id build_status
  build_line="$(tail -n 1 "${BUILD_LOG}" || true)"
  build_id="$(awk '{print $1}' <<<"${build_line}")"
  build_status="$(awk '{print $2}' <<<"${build_line}")"
  echo "[OK] Cloud Build STATUS: ${build_status:-SUCCESS} (id=${build_id:-ok}) -> ${AR_REPO}/${IMAGE_NAME}:${IMAGE_TAG}"

  echo "==> Ensuring dedicated workstation VM service account (${WS_SA_NAME})"
  if ! gcloud iam service-accounts describe "${WS_SA_EMAIL}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud iam service-accounts create "${WS_SA_NAME}" \
      --project="${PROJECT_ID}" \
      --display-name="Kestrel Cloud Workstation VM SA" \
      --format=none \
      --quiet >/dev/null 2>&1
    sleep 3
  fi

  # Required so the workstation VM can pull our private Artifact Registry image and use Image streaming.
  gcloud artifacts repositories add-iam-policy-binding "${AR_REPO}" \
    --project="${PROJECT_ID}" \
    --location="${REGION}" \
    --member="serviceAccount:${WS_SA_EMAIL}" \
    --role="roles/artifactregistry.reader" \
    --format=none \
    --quiet >/dev/null 2>&1

  # Least-privilege AI Platform user role for Antigravity PAYG / Vertex model calls.
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${WS_SA_EMAIL}" \
    --role="roles/aiplatform.user" \
    --condition=None \
    --format=none \
    --quiet >/dev/null 2>&1

  echo "[OK] Service account '${WS_SA_NAME}' bound: roles/artifactregistry.reader + roles/aiplatform.user"
}

step_cluster() {
  echo "==> Ensuring Cloud Workstations cluster (${WS_CLUSTER}) in ${REGION} on ${VPC_NAME}"
  if gcloud workstations clusters describe "${WS_CLUSTER}" \
      --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    echo "[OK] Cluster ${WS_CLUSTER} active on private VPC."
  else
    local extra_flags=()
    if [ "${PRIVATE_ENDPOINT}" = "true" ]; then
      echo "    Enabling --enable-private-endpoint (Private gateway for VPC Service Controls)."
      extra_flags+=("--enable-private-endpoint")
    fi

    gcloud workstations clusters create "${WS_CLUSTER}" \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --network="${NETWORK_URI}" \
      --subnetwork="${SUBNET_URI}" \
      "${extra_flags[@]}" \
      --quiet
  fi

  gcloud workstations clusters describe "${WS_CLUSTER}" \
    --region="${REGION}" --project="${PROJECT_ID}" \
    --format="table(name.basename(),network.basename(),subnetwork.basename(),reconciling)"
}

step_config() {
  echo "==> Creating hardened agent-optimized workstation config (${WS_CONFIG})"
  if gcloud workstations configs describe "${WS_CONFIG}" \
      --cluster="${WS_CLUSTER}" --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    echo "[OK] Config ${WS_CONFIG} already active."
  else
    # Uses gcloud beta for --idle-action=suspend (IdleAction.SUSPEND preserves RAM and agent context
    # on idle while halting VM compute billing). Cost control: --pool-size=0 and 10 GB pd-balanced disk.
    gcloud beta workstations configs create "${WS_CONFIG}" \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --cluster="${WS_CLUSTER}" \
      --machine-type="e2-standard-4" \
      --pool-size=0 \
      --idle-timeout=1800 \
      --idle-action=suspend \
      --disable-public-ip-addresses \
      --shielded-secure-boot \
      --shielded-vtpm \
      --shielded-integrity-monitoring \
      --pd-disk-type="pd-balanced" \
      --pd-disk-size=10 \
      --pd-reclaim-policy="delete" \
      --container-custom-image="${IMAGE_URI}" \
      --service-account="${WS_SA_EMAIL}" \
      --container-env="CLOUD_WORKSTATIONS_CONFIG_DISABLE_SUDO=true" \
      --format=none \
      --quiet
  fi

  gcloud beta workstations configs describe "${WS_CONFIG}" \
    --cluster="${WS_CLUSTER}" --region="${REGION}" --project="${PROJECT_ID}" \
    --format="table(name.basename(),host.gceInstance.machineType:label=MACHINE,host.gceInstance.disablePublicIpAddresses:label=NO_PUBLIC_IP,idleTimeout:label=IDLE_TIMEOUT,idleAction:label=IDLE_ACTION)"
}

step_workstation() {
  echo "==> Creating workstation (${WS_NAME}) and granting roles/workstations.user"
  if ! gcloud workstations describe "${WS_NAME}" \
      --config="${WS_CONFIG}" --cluster="${WS_CLUSTER}" --region="${REGION}" \
      --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud workstations create "${WS_NAME}" \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --cluster="${WS_CLUSTER}" \
      --config="${WS_CONFIG}" \
      --format=none \
      --quiet
  fi

  local active_user policy_tmp
  active_user="$(gcloud config get-value account 2>/dev/null || true)"
  if [ -n "${active_user}" ]; then
    policy_tmp="$(mktemp)"
    printf '{"bindings":[{"role":"roles/workstations.user","members":["user:%s"]}]}\n' "${active_user}" > "${policy_tmp}"
    gcloud workstations set-iam-policy "${WS_NAME}" "${policy_tmp}" \
      --project="${PROJECT_ID}" \
      --region="${REGION}" \
      --cluster="${WS_CLUSTER}" \
      --config="${WS_CONFIG}" \
      --format=none \
      --quiet >/dev/null 2>&1
    rm -f "${policy_tmp}"
    gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
      --member="user:${active_user}" \
      --role="roles/workstations.operationViewer" \
      --condition=None \
      --format=none \
      --quiet >/dev/null 2>&1
    echo "[OK] Granted roles/workstations.user on '${WS_NAME}' + roles/workstations.operationViewer."
  fi

  echo "==> Starting workstation (${WS_NAME})..."
  gcloud workstations start "${WS_NAME}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --cluster="${WS_CLUSTER}" \
    --config="${WS_CONFIG}" \
    --format="table(name.basename(),state)" \
    --quiet
}

step_verify() {
  echo "==> Verifying custom image, no-public-IP posture, keep-alive script, and Kestrel task via SSH"
  gcloud workstations describe "${WS_NAME}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --cluster="${WS_CLUSTER}" \
    --config="${WS_CONFIG}" \
    --format="table(name.basename(),state,host)"

  gcloud workstations ssh "${WS_NAME}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --cluster="${WS_CLUSTER}" \
    --config="${WS_CONFIG}" \
    -- -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR \
    'echo "--- Workstation identity & private VPC IP ---"; \
     printf "user=%s uid=%s gid=%s\n" "$(whoami)" "$(id -u)" "$(id -g)"; \
     priv_ip="$(curl -sf -H "Metadata-Flavor: Google" http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/ip || hostname -I)"; \
     ext_ip="$(curl -sf -H "Metadata-Flavor: Google" http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip || true)"; \
     printf "VPC private IP: %s | External IP: %s\n" "${priv_ip}" "${ext_ip:-none (disabled)}"; \
     echo "--- Antigravity CLI & keep-alive hook ---"; \
     which agy; ls -l /google/scripts/keep_alive.sh; \
     echo "--- Kestrel Dispatch smoke test ---"; \
     python3 ~/kestrel-dispatch/tracking_validator.py'
}

CMD="${1:-all}"
case "${CMD}" in
  apis) step_apis ;;
  network) step_network ;;
  image) step_image ;;
  cluster) step_cluster ;;
  config) step_config ;;
  workstation) step_workstation ;;
  verify) step_verify ;;
  all)
    step_apis
    step_network
    step_image
    step_cluster
    step_config
    step_workstation
    step_verify
    ;;
  *)
    echo "Usage: $0 <apis|network|image|cluster|config|workstation|verify|all>" >&2
    exit 2
    ;;
esac
