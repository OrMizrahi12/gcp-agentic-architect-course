# Exam Section 4.2 Card: Deploying ADK Agents to GKE (L8.4)

## 1. Runtime Selection Matrix (Agent Runtime vs Cloud Run vs GKE)
| Runtime        | Best Exam Fit                  | Key Limit / Cost       |
|----------------|--------------------------------|------------------------|
| Agent Runtime  | Managed sessions/memory/A2A,   | No custom MCP server   |
| (GEAP)         | built-in Agent Identity        | hosting; managed tier  |
| Cloud Run      | Stateless HTTP containers,     | 60-min request cap;    |
|                | scale-to-zero, custom MCP/HTTP | bring external session |
| GKE Autopilot  | Pod-billed K8s, default WIF &  | $0.10/hr after 1 free  |
|                | Dataplane V2, gVisor, GPU/TPU  | cluster + Pod compute  |
| GKE Standard   | Privileged DaemonSets, custom  | You manage nodes &     |
|                | kernels/microVMs/Substrate     | --workload-pool flag   |

## 2. When GKE Is the REQUIRED Exam Answer
- Self-hosted open-weight LLMs (Llama/Gemma via vLLM on GPUs/TPUs) +
  GKE Inference Gateway (prefix-cache routing, dynamic LoRA, priority).
- Strict Kubernetes platform: sidecars, Istio/Cloud Service Mesh,
  NetworkPolicy/FQDNNetworkPolicy, or gVisor / Agent Sandbox isolation.
- Long-running stateful agent pods exceeding Cloud Run's 60-min HTTP cap
  or needing StatefulSets, Hyperdisk, or Filestore RWX volumes.
- Custom scheduling/accelerators (ComputeClasses, multi-GPU/TPU pods).

## 3. Workload Identity Federation for GKE Cheat Sheet
- Autopilot: ALWAYS enabled by default (rejects Standard nodeSelector).
- Standard: enable --workload-pool=PROJECT_ID.svc.id.goog on cluster
  AND --workload-metadata=GKE_METADATA on node pools.
- Recommended (Direct IAM Principal — zero IAM SA, zero JSON keys):
  principal://iam.googleapis.com/projects/PROJECT_NUMBER/locations/
  global/workloadIdentityPools/PROJECT_ID.svc.id.goog/
  subject/ns/NAMESPACE/sa/KSA_NAME
- Legacy Impersonation (only when an API limits direct federation):
  roles/iam.workloadIdentityUser + iam.gke.io/gcp-service-account.
- Strict Egress NetworkPolicy: allow GKE metadata server
  169.254.169.254:80 & 169.254.169.252:988 so STS token exchange works.

## 4. Four Named Exam Section 4.2 GKE Traps
1. Static JSON Key Trap: mounting SA key JSON in a K8s Secret fails
   least-privilege security; always use Workload Identity Federation.
2. Over-Engineering GKE Trap: picking GKE when Cloud Run (stateless HTTP
   under 60m) or Agent Runtime (managed sessions/memory) fits better.
3. Standard vs Autopilot WIF Trap: Autopilot enables WIF automatically;
   Standard needs --workload-pool + GKE_METADATA, and adk deploy gke
   uses ns/default/sa/default unless you bind it (else 403 error).
4. Idle Cluster Bill Trap: GKE Free Tier covers ONE Autopilot or zonal
   Standard cluster ($74.40/mo); extra clusters bill $0.10/hr + Pods.
   Delete lab clusters cleanly (--quiet) to return to $0.00/hr idle.
