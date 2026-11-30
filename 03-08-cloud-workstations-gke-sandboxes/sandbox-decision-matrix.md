# Coding-Agent Sandbox Decision Matrix (Exam Section 2.1)

Verified against official Google Cloud & Antigravity documentation on **2026-11-26**.

## 1. Three-Layer Sandbox Comparison

| Dimension | Antigravity Local Sandbox (L3.7) | Cloud Workstations (L3.8) | GKE Sandbox (`gVisor` / `microvm`) + Agent Sandbox (L3.8) |
|---|---|---|---|
| **Isolation boundary** | OS-native process sandbox (Linux namespaces, macOS `sandbox-exec`, Windows AppContainer) on one developer's laptop | Dedicated Compute Engine VM (Shielded / Confidential VM) + custom container image inside your organization's VPC | Kernel-level isolation per Pod via **gVisor** (userspace kernel) or **microVMs** (Cloud Hypervisor nested VM) on GKE nodes |
| **Primary workload pattern** | Fast local single-developer iteration, local unit tests, quick prototypes | Interactive **human + coding agent** development in browser IDE / SSH with a centrally governed golden image | **Ephemeral, high-density, multi-tenant, CI/CD, or autonomous** coding-agent code execution at scale |
| **Source code & data residency** | Source code stays on the local endpoint (laptop) | **Zero local source exfiltration** — code never leaves the VPC; supports **VPC Service Controls** + `--enable-private-endpoint` (PSC) | Ephemeral Pod storage or isolated PVCs inside private GKE nodes; default-deny `NetworkPolicy` + `FQDNNetworkPolicy` |
| **Network egress control** | Local OS network disabled by default; per-domain `read_url` rules | Private VPC + `--disable-public-ip-addresses` + Private Google Access / Cloud NAT / VPC-SC perimeter | Per-Pod L4 `NetworkPolicy` (blocks `169.254.169.254` metadata & RFC 1918) + L7 `FQDNNetworkPolicy` |
| **Persistence & idle behavior** | Local filesystem on laptop | Persistent `/home` disk (`10`–`1000` GB) + **`IdleAction.SUSPEND`** (`--idle-action=suspend`) + `/google/scripts/keep_alive.sh` hooks | Ephemeral by default; optional PVCs, **GKE Pod snapshots** (gVisor, 3–5 s restore), and **`SandboxWarmPool`** (<1 s claim) |
| **Identity & IAM** | Developer's local credentials (`gcloud` ADC / personal plan / GE user) | `roles/workstations.user` on workstation + dedicated VM SA (`--service-account`) + `CLOUD_WORKSTATIONS_CONFIG_DISABLE_SUDO=true` | `automountServiceAccountToken: false` + **Workload Identity Federation for GKE** or **Agent Identity for GKE** (Preview) |
| **Scaling & ops overhead** | Zero ops, does not scale beyond 1 machine | Managed per-developer environments (low ops, 1 cluster per region serves many developers) | Elastic Kubernetes autoscaling to hundreds/thousands of concurrent sandboxes; Autopilot removes node management |
| **Verified pricing model (2026-11-26)** | **$0** beyond model API calls | **$0.20/hr** cluster control plane (even when idle!) + **$0.05 × vCPU/hr** management fee + VM compute + PD | **$0.10/hr** cluster fee (**free for 1 Autopilot or zonal Standard cluster** via $74.40/mo credit) + Autopilot per-Pod billing ($0.0445/vCPU-hr, $0.00492/GiB-hr); open-source Agent Sandbox controller is $0 |
| **Exam Section 2.1 trigger phrases** | *"single developer"*, *"zero cloud setup"*, *"fast local iteration"*, *"deny > ask > allow"* | *"managed browser IDE"*, *"consistent custom golden image across team"*, *"no source code on laptops"*, *"inside org VPC / VPC-SC"*, *"persistent home directory"* | *"untrusted LLM-generated code"*, *"kernel-level isolation"*, *"gVisor / microVM"*, *"multi-tenant"*, *"ephemeral per-task CI/autonomous runs"*, *"strict per-Pod NetworkPolicy"*, *"sub-second warm pool"* |

## 2. GKE Deep-Dive: Agent Sandbox vs. Agent Substrate & gVisor vs. microVMs

- **GKE Sandbox (`runtimeClassName: gvisor` vs `microvm`):**
  - **gVisor:** Userspace kernel (<100 ms start, works on **GKE Autopilot by default** and Standard, supports **GPUs/TPUs** and **Pod snapshots**).
  - **microVMs (Cloud Hypervisor + Kata):** Dedicated guest kernel (1–2 s start, full Linux syscall compatibility, requires **GKE Standard** with nested virtualization, no Autopilot, no GPUs/TPUs, no Pod snapshots).
- **Agent Sandbox (Pod-based, `kubernetes-sigs/agent-sandbox` `v1.0.6`) vs. Agent Substrate (Actor-based):**
  - **Agent Sandbox:** Dedicated Pod per agent (`Sandbox`, `SandboxTemplate`, `SandboxClaim`, `SandboxWarmPool`, `secure-sandbox-policy` VAP). Works on **GKE Autopilot & Standard**, supports GPUs/TPUs and full `PodSpec`.
  - **Agent Substrate:** Actor-based runtime sharing warm `WorkerPool` Pods with <1 s Cloud Storage checkpoints and built-in Envoy egress credential injection. Recommended by Google for high-idle CPU agent fleets, but requires **GKE Standard 1.37+ x86** (no Autopilot, no GPUs/TPUs).

## 3. Named Section 2.1 Exam Traps

1. **Cloud Workstations vs. GKE Sandbox confusion:** A Cloud Workstation is a *per-developer interactive environment* inside your VPC (one VM per developer, persistent `/home`, low ops). It is **NOT** a high-density, ephemeral, multi-tenant execution farm for running untrusted LLM-generated code from thousands of autonomous tasks — that is **GKE Sandbox / Agent Sandbox** (`gVisor` / `microvm`).
2. **Putting `/home` files in a Cloud Workstations Dockerfile:** At runtime, Cloud Workstations mounts the Persistent Disk over `/home`, hiding anything written to `/home` at image build time. Install tools system-wide (e.g. `/usr/local/bin`) and initialize `/home/user` via `/etc/workstation-startup.d/2xx_*.sh`.
3. **Thinking a regular GKE container isolates the host kernel:** Standard `containerd` containers share the node's Linux kernel. Untrusted LLM-generated code requires **GKE Sandbox (`runtimeClassName: gvisor` or `microvm`)** plus dropped capabilities, non-root, read-only rootfs, `automountServiceAccountToken: false`, and a `NetworkPolicy` blocking `169.254.169.254`.
4. **Cloud Workstations hidden idle cost:** Stopping every workstation does **NOT** stop the **$0.20/hr** workstation cluster control plane fee ($144/month), and disabling `workstations.googleapis.com` does **NOT** delete resources. Always delete `workstation -> config -> cluster`.
