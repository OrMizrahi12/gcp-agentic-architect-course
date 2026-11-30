# Lesson 3.8 — Sandboxes in the Cloud: Cloud Workstations and GKE

This standalone kit contains all custom container definitions, private-VPC provisioning scripts, hardened GKE Sandbox (`gVisor`) and Kubernetes SIG Apps **Agent Sandbox** manifests, offline validation tests, the Section 2.1 decision matrix, and the `$0.00/hr` bottom-up cleanup script for **Lesson 3.8: Cloud Workstations and GKE sandboxes** in the *Google Cloud Certified Professional Agentic Architect* course (Exam Guide **Section 2.1** — *Using coding agents in secure sandboxes: GKE, Cloud Workstations, Antigravity*).

All CLI flags, API versions, security controls, Agent Sandbox CRDs (`v1.0.6`), and pricing figures were verified against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`workstation/Dockerfile`](workstation/Dockerfile) — Custom Cloud Workstations container image extending `code-oss:latest`, refreshing preinstalled APT keys, installing Python, `jq`, `ripgrep`, and Antigravity CLI system-wide under `/usr/local/bin/agy`, and installing the boot-time startup script into `/etc/workstation-startup.d/`.
- [`workstation/cloudbuild.yaml`](workstation/cloudbuild.yaml) — Cloud Build recipe building the custom workstation image in your region's Artifact Registry (`CLOUD_LOGGING_ONLY`).
- [`workstation/210_setup-kestrel-agent.sh`](workstation/210_setup-kestrel-agent.sh) — Boot-time startup script (`> 200` prefix so it runs after `010_add-user.sh` mounts the persistent `/home` disk) seeding `/home/user/.gemini/antigravity-cli/settings.json`, copying `/google/samples/agents/keepalive/gemini`, and creating the Kestrel Couriers `tracking_validator.py` smoke test.
- [`workstation/provision_workstation.sh`](workstation/provision_workstation.sh) — Idempotent Cloud Workstations workflow (`apis`, `network`, `image`, `cluster`, `config`, `workstation`, `verify`, `all`) creating a private VPC + Private Google Access + Cloud NAT, dedicated VM service account (`roles/artifactregistry.reader` + `roles/aiplatform.user`), Shielded VM config with `--disable-public-ip-addresses`, `--pool-size=0`, `--idle-timeout=1800`, `--idle-action=suspend`, `CLOUD_WORKSTATIONS_CONFIG_DISABLE_SUDO=true`, optional `PRIVATE_ENDPOINT=true` (`--enable-private-endpoint` for VPC Service Controls), and live IAM-tunneled `gcloud workstations ssh` verification.
- [`gke/agent-sandbox-pod.yaml`](gke/agent-sandbox-pod.yaml) — Six-document hardened Kubernetes manifest: Restricted Pod Security Standards `Namespace`, `ServiceAccount` (`automountServiceAccountToken: false`), default-deny + scoped-egress `NetworkPolicy` pair (blocking RFC 1918 and `169.254.0.0/16` metadata), `ConfigMap` (`run_agent_task.py`), and `Pod` (`runtimeClassName: gvisor`, `nodeSelector: sandbox.gke.io/runtime: gvisor`, `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities.drop: ["ALL"]`, resource limits, bounded `emptyDir` volumes).
- [`gke/agent-sandbox-crd-template.yaml`](gke/agent-sandbox-crd-template.yaml) — Kubernetes SIG Apps **Agent Sandbox** (`v1.0.6`, `extensions.agents.x-k8s.io/v1beta1`) `SandboxTemplate` and `SandboxWarmPool` blueprint for sub-second isolated gVisor claims.
- [`gke/deploy_gke_sandbox.sh`](gke/deploy_gke_sandbox.sh) — GKE Autopilot (`--enable-private-nodes`) deployment and live kernel-isolation verification script (`cluster`, `apply`, `verify`, `crd-install`, `all`) proving control-plane `runtimeClassName=gvisor`, Pod `4.19.0-gvisor` vs. Host `6.x` kernel, active `NetworkPolicy` rules, blocked `/etc` writes, blocked `169.254.169.254` metadata, and passing Kestrel tracking tests.
- [`sandbox-decision-matrix.md`](sandbox-decision-matrix.md) — Section 2.1 decision framework stacking **Antigravity Local Sandbox**, **Cloud Workstations**, and **GKE Sandbox (`gVisor` / `microvm`) + Agent Sandbox / Agent Substrate**, plus four named exam traps.
- [`cleanup.sh`](cleanup.sh) — Safe-by-default teardown script (`--dry-run` default, `--apply` to delete) enforcing strict bottom-up Cloud Workstations deletion (`workstation -> config -> cluster`), GKE Autopilot cluster deletion, Artifact Registry, lab service account, and VPC networking so hourly spend drops to **`$0.00/hr`**.
- [`test_cloud_sandboxes.py`](test_cloud_sandboxes.py) — Zero-cost offline standard-library validation suite (`unittest` / `pytest` compatible) checking Dockerfile rules, startup script behavior, Kubernetes/CRD hardening, shell syntax (`bash -n`), and `cleanup.sh --dry-run` ordering.

## Prerequisites

- **Offline checks (`$0.00`):** Python `>= 3.10` and `bash`.
- **Live Google Cloud run:** `gcloud` (with `beta` component installed for `--idle-action=suspend`), `kubectl` + `gke-gcloud-auth-plugin`, and a Google Cloud project with billing enabled (override `PROJECT_ID` and `REGION`; default region is `us-central1`).

## Quick start (offline validation, `$0.00`)

```bash
# 1. Run all offline manifest, Dockerfile, script, and cleanup tests
python3 -B -m unittest discover -v

# 2. Check shell syntax across every script
bash -n workstation/210_setup-kestrel-agent.sh workstation/provision_workstation.sh gke/deploy_gke_sandbox.sh cleanup.sh

# 3. Preview the mandatory bottom-up cleanup plan ($0.00/hr target)
PROJECT_ID=my-sandbox-project ./cleanup.sh --dry-run

# 4. Review the Section 2.1 decision matrix and exam traps
cat sandbox-decision-matrix.md
```

## Live Google Cloud workflow

```bash
export PROJECT_ID="$(gcloud config get-value project)"
export REGION="us-central1"

# --- Part 1: Custom-image Cloud Workstation in a private VPC ---
./workstation/provision_workstation.sh apis
./workstation/provision_workstation.sh network
./workstation/provision_workstation.sh image
# Optional VPC Service Controls private gateway: PRIVATE_ENDPOINT=true ./workstation/provision_workstation.sh cluster
./workstation/provision_workstation.sh cluster
./workstation/provision_workstation.sh config
./workstation/provision_workstation.sh workstation
./workstation/provision_workstation.sh verify

# --- Part 2: Hardened GKE Sandbox (gVisor) on private-nodes Autopilot ---
./gke/deploy_gke_sandbox.sh cluster
./gke/deploy_gke_sandbox.sh apply
./gke/deploy_gke_sandbox.sh verify

# Optional: install open-source Agent Sandbox CRDs (v1.0.6) + SandboxWarmPool
# ./gke/deploy_gke_sandbox.sh crd-install

# --- Part 3: Mandatory bottom-up cleanup ($0.00/hr idle) ---
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost awareness & mandatory cleanup

- **Cloud Workstations:** **`$0.20 / cluster / hour`** (`$144/month` for 30 days) **even when zero workstations are running**, plus **`$0.05 × vCPUs / hour`** per active workstation, Compute Engine VM compute, and Persistent Disk storage (`pd-balanced` ~$0.10/GB-month). Stopping workstations or disabling `workstations.googleapis.com` does **not** stop the cluster fee; delete strictly bottom-up (`workstation -> config -> cluster`) with `./cleanup.sh --apply`.
- **GKE Autopilot & Agent Sandbox:** **`$0.10 / cluster / hour`** management fee (**covered by Google Cloud's `$74.40/month` GKE Free Tier credit for 1 Autopilot or zonal Standard cluster per billing account**), plus Autopilot per-Pod billing only while Pods run (`us-central1` general-purpose: `$0.0445/vCPU-hr`, `$0.0049225/GiB-hr`). The open-source `kubernetes-sigs/agent-sandbox` controller carries `$0` software license fees.
- **After `./cleanup.sh --apply`:** Expected ongoing hourly spend is **`$0.00/hr`**.

## Official documentation (verified 2026-11-26)

- Cloud Workstations — Agent-optimized development: https://docs.cloud.google.com/workstations/docs/agent-optimized-development
- Cloud Workstations — Customize container images & base images: https://docs.cloud.google.com/workstations/docs/customize-container-images
- Cloud Workstations — VPC Service Controls & private clusters: https://docs.cloud.google.com/workstations/docs/configure-vpc-service-controls-private-clusters
- Cloud Workstations — Access control, SSH support & delete resources: https://docs.cloud.google.com/workstations/docs/access-control
- Cloud Workstations pricing: https://cloud.google.com/workstations/pricing
- GKE Sandbox (`gVisor` & `microvm`): https://docs.cloud.google.com/kubernetes-engine/docs/concepts/sandbox-pods
- Agent Sandbox on GKE (`kubernetes-sigs/agent-sandbox`): https://docs.cloud.google.com/kubernetes-engine/docs/concepts/machine-learning/agent-sandbox
- Plan an architecture for AI agent workloads on GKE: https://docs.cloud.google.com/kubernetes-engine/docs/concepts/machine-learning/agent-workloads
- GKE Autopilot security & Agent Identity for GKE: https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-security
- GKE pricing: https://cloud.google.com/kubernetes-engine/pricing
