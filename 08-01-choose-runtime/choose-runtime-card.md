# Exam Card L8.1: Choose a Runtime (Agent Runtime vs Cloud Run vs GKE)

Exam Guide Section `4.2` (*Select the deployment runtime: Agent Runtime,
Cloud Run, GKE*). All limits & prices verified live `2026-11-26`.

## 1. Three-Way Comparison Matrix

| Dimension | Agent Runtime | Cloud Run | GKE (Autopilot / Std) |
|---|---|---|---|
| Former / API | Vertex AI Agent Engine (`ReasoningEngine`) | Services, Jobs, Worker Pools, Instances | Kubernetes Autopilot & Standard clusters |
| Built for | Turnkey ADK/OSS agent hosting + least ops | Custom MCP, any container, 1x GPU, batch | Multi-GPU/TPU, gVisor pods, mesh, StatefulSets |
| Languages | 6 deploy sources (incl. Dockerfile/OCI via Contract) | Any container language or framework | Any container language or framework |
| GPU / TPU | **NONE** (CPU & RAM only) | **Max 1 GPU/inst** (L4 or RTX PRO 6000) | Multi-GPU (H100/H200/B200) & TPUs |
| Custom MCP | **NOT supported** | **Services** only (Streamable HTTP) | Yes (containerized in cluster) |
| CPU / RAM | 1,2,4,6,8 vCPU; 1-32 GiB (def 4/4Gi) | <=8 vCPU, <=32 GiB (20/80+ w/ RTX6000) | Full Compute Engine node sizes |
| Max Timeout | 15m stream; 10m bidi; 32 MiB body cap | 60m Service; **7d Job** (12h GPU Job) | Unbounded (Pod lifecycle) |
| Sessions & Identity | Built-in Agent Identity, Sessions, Memory Bank, Code Exec, Registry | Built-in Agent Identity & Registry; remote Sessions/Memory or Cloud SQL | Workload Identity (Agent Identity Preview); StatefulSets + PDs or remote |
| Networking & CMEK | VPC-SC / PSC-I (caps max_instances=100); **CMEK single-region only** | `--ingress=internal` (404 pre-IAM), Direct VPC, IAM/IAP | Private nodes, Dataplane V2 NetworkPolicy, Cloud Service Mesh |
| Cost Model (`us-central1`) | `$0.085/vCPU-h`, `$0.009/GiB-h`; idle turns unbilled; `min=0` `$0/hr` | Req `$0.086/vCPU-h`; L4 `$0.672/h`; `min=0` `$0/hr`; generous Free Tier | `$0.10/cluster-h` (1st Autopilot/zonal free `$74.40/mo`); `$0.0445/vCPU-h` Pod; CUDs/Spot |

## 2. Three-Step Runtime Decision Tree

```text
Step 1: Need >1 GPU/pod, H100/B200/TPU, gVisor/microVM Agent Sandbox,
        StatefulSets + PDs, Cloud Service Mesh, or hybrid K8s + CUDs?
        YES -> GKE (Autopilot or Standard)

Step 2: Need custom MCP server hosting, single L4/RTX PRO 6000 GPU,
        Jobs (>60m up to 7d) / Worker Pools, or custom non-contract HTTP?
        YES -> Cloud Run (Service, Job, Worker Pool, or Instance)

Step 3: Want turnkey managed agent hosting (Identity, Sessions, Memory,
        Code Exec, Registry, Gemini Enterprise) with least ops overhead?
        YES -> Agent Runtime (single region if CMEK is required)
```

## 3. Hard Gemini Hosting Rule

```text
Gemini models are API-only on Agent Platform (Vertex AI).
You can NEVER host or serve Gemini on Cloud Run or GKE.
Self-hosting applies ONLY to open models (e.g., Gemma 4) or custom weights.
```

## 4. Five Named Section 4.2 Exam Traps

1. **Custom MCP Server on Agent Runtime:** Agent Runtime orchestrates MCP
   clients and tools, but **never** hosts custom MCP servers. Deploy custom
   Streamable HTTP MCP servers to a **Cloud Run Service** or **GKE**.
2. **Self-Hosting Gemini on Cloud Run or GKE:** Always eliminate any option
   claiming to run Gemini containers on Cloud Run or GKE.
3. **Cloud Run ADK Without `--session_service_uri` (or >60m Service):**
   Omitting `--session_service_uri` falls back to `InMemorySessionService`
   (lost on recycle; `--session-affinity` is best-effort only). Tasks over
   60 minutes hit HTTP `504` on Services; move them to **Cloud Run Jobs**.
4. **GKE for "Least Ops" or Cloud Run for Multi-GPU:** Never pick GKE for a
   standard Python ADK agent asking for minimal operational overhead, and
   never pick Cloud Run for `>1` GPU tensor parallelism, H100/B200, or TPUs.
5. **Outdated Agent Runtime Myths (Python, CMEK, Idle):** Agent Runtime now
   accepts Dockerfiles/OCI images via the Runtime Contract, still caps at
   0 GPUs / 32 MiB payload / 15-min stream, and **forbids CMEK** on
   multi-regional endpoints (`us`/`eu`). Idle time between turns isn't billed.
