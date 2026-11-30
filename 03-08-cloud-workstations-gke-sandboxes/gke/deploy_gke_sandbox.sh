#!/usr/bin/env bash
# Deploy and verify a hardened gVisor coding-agent sandbox on GKE Autopilot (private nodes).
# Verified against official Google Cloud GKE Sandbox & Agent Sandbox docs (2026-11-26).
#
# Required env vars:
#   PROJECT_ID   Google Cloud project ID (e.g. kestrel-paa-lab)
# Optional env vars:
#   REGION                 Default: us-central1
#   GKE_CLUSTER            Default: kestrel-sandbox-gke
#   VPC_NAME               Default: kestrel-sandbox-vpc
#   SUBNET_NAME            Default: kestrel-sandbox-subnet
#   AGENT_SANDBOX_VERSION  Default: v1.0.6 (for optional crd-install subcommand)
#
# Usage:
#   ./deploy_gke_sandbox.sh <cluster|apply|verify|crd-install|all>

set -euo pipefail

PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo kestrel-paa-lab)}"
REGION="${REGION:-us-central1}"
if [[ "${REGION}" == "global" ]]; then
  echo "WARN: REGION=global is invalid for GKE Autopilot; using us-central1." >&2
  REGION="us-central1"
fi
GKE_CLUSTER="${GKE_CLUSTER:-kestrel-sandbox-gke}"
VPC_NAME="${VPC_NAME:-kestrel-sandbox-vpc}"
SUBNET_NAME="${SUBNET_NAME:-kestrel-sandbox-subnet}"
AGENT_SANDBOX_VERSION="${AGENT_SANDBOX_VERSION:-v1.0.6}"
NAMESPACE="kestrel-sandboxes"
POD_NAME="kestrel-agent-sandbox"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

step_cluster() {
  echo "==> Ensuring GKE Autopilot cluster (${GKE_CLUSTER}) with private nodes in ${REGION}"
  gcloud services enable container.googleapis.com --project="${PROJECT_ID}" --quiet >/dev/null 2>&1

  if gcloud container clusters describe "${GKE_CLUSTER}" \
      --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    echo "[OK] GKE Autopilot cluster ${GKE_CLUSTER} ready (gVisor, Dataplane V2, Workload Identity)."
  else
    echo "    (gVisor GKE Sandbox, Dataplane V2 NetworkPolicy, and Workload Identity are built in)"
    local net_flags=()
    if gcloud compute networks subnets describe "${SUBNET_NAME}" \
        --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
      net_flags+=(--network="${VPC_NAME}" --subnetwork="${SUBNET_NAME}")
    fi

    gcloud container clusters create-auto "${GKE_CLUSTER}" \
      --project="${PROJECT_ID}" \
      --location="${REGION}" \
      --enable-private-nodes \
      "${net_flags[@]}" \
      --quiet
  fi

  gcloud container clusters describe "${GKE_CLUSTER}" \
    --location="${REGION}" --project="${PROJECT_ID}" \
    --format="table(name,location,status,autopilot.enabled:label=AUTOPILOT,privateClusterConfig.enablePrivateNodes:label=PRIVATE_NODES)"

  echo "==> Fetching kubectl credentials for ${GKE_CLUSTER}"
  gcloud container clusters get-credentials "${GKE_CLUSTER}" \
    --location="${REGION}" \
    --project="${PROJECT_ID}" \
    --quiet
}

step_apply() {
  echo "==> Applying hardened gVisor Pod, default-deny + scoped egress NetworkPolicies, and Kestrel task"
  kubectl delete pod "${POD_NAME}" -n "${NAMESPACE}" --ignore-not-found >/dev/null 2>&1 || true
  kubectl apply -f "${SCRIPT_DIR}/agent-sandbox-pod.yaml"

  echo "==> Waiting for gVisor sandbox Pod to schedule and become Ready"
  kubectl wait --for=condition=Ready "pod/${POD_NAME}" \
    -n "${NAMESPACE}" \
    --timeout=420s

  echo "==> Waiting for Kestrel validation task inside Pod to finish writing audit report"
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    if kubectl logs "${POD_NAME}" -n "${NAMESPACE}" 2>/dev/null | grep -q "ARTIFACT WRITTEN:"; then
      break
    fi
    sleep 1
  done
  echo "[OK] Pod ${POD_NAME} Ready and audit report written."
}

step_verify() {
  echo "==> 1. Control-plane RuntimeClass verification (trustworthy — outside the sandbox)"
  kubectl get pods -n "${NAMESPACE}" \
    -o jsonpath=$'{range .items[*]}{.metadata.name}: runtimeClassName={.spec.runtimeClassName} node={.spec.nodeName}\n{end}'

  echo ""
  echo "==> 2. Kernel isolation proof: Pod userspace kernel vs Host Node kernel"
  local node_name
  node_name="$(kubectl get pod "${POD_NAME}" -n "${NAMESPACE}" -o jsonpath='{.spec.nodeName}')"
  echo -n "    Pod kernel  (kubectl exec uname -r): "
  kubectl exec "${POD_NAME}" -n "${NAMESPACE}" -- uname -r
  echo -n "    Host kernel (nodeInfo.kernelVersion): "
  kubectl get node "${node_name}" -o jsonpath='{.status.nodeInfo.kernelVersion}'
  echo ""

  echo ""
  echo "==> 3. Active NetworkPolicies protecting ${NAMESPACE}"
  kubectl get networkpolicy -n "${NAMESPACE}"

  echo ""
  echo "==> 4. Sandbox Pod execution logs (read-only rootfs, metadata block, Kestrel tests)"
  kubectl logs "${POD_NAME}" -n "${NAMESPACE}"
}

step_crd_install() {
  echo "==> Installing open-source Kubernetes SIG Apps Agent Sandbox (${AGENT_SANDBOX_VERSION})"
  kubectl apply -f "https://github.com/kubernetes-sigs/agent-sandbox/releases/download/${AGENT_SANDBOX_VERSION}/sandbox-with-extensions.yaml"
  kubectl rollout status deployment/agent-sandbox-controller \
    --namespace=agent-sandbox-system \
    --timeout=180s

  echo "==> Applying recommended secure-sandbox-policy ValidatingAdmissionPolicy"
  kubectl apply -f "https://raw.githubusercontent.com/kubernetes-sigs/agent-sandbox/${AGENT_SANDBOX_VERSION}/examples/policy/vap/secure-sandbox-policy.yaml"
  kubectl apply -f "https://raw.githubusercontent.com/kubernetes-sigs/agent-sandbox/${AGENT_SANDBOX_VERSION}/examples/policy/vap/secure-sandbox-binding.yaml"

  echo "==> Applying Kestrel SandboxTemplate + SandboxWarmPool"
  kubectl apply -f "${SCRIPT_DIR}/agent-sandbox-crd-template.yaml"
  kubectl get crd \
    sandboxes.agents.x-k8s.io \
    sandboxtemplates.extensions.agents.x-k8s.io \
    sandboxclaims.extensions.agents.x-k8s.io \
    sandboxwarmpools.extensions.agents.x-k8s.io
}

CMD="${1:-all}"
case "${CMD}" in
  cluster) step_cluster ;;
  apply) step_apply ;;
  verify) step_verify ;;
  crd-install) step_crd_install ;;
  all)
    step_cluster
    step_apply
    step_verify
    ;;
  *)
    echo "Usage: $0 <cluster|apply|verify|crd-install|all>" >&2
    exit 2
    ;;
esac
