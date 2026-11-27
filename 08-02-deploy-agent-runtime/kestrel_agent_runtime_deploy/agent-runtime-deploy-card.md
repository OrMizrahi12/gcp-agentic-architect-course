# Exam Card — Section 4.2: Deploy to Agent Runtime (Checked 2026-11-26)

## 1. Three Deployment Paths (6 Sources: Git/DevConnect/Src/Docker/Img/SDK)
| Path           | Primary Command / Call       | Key Flags / Defaults    |
|----------------|------------------------------|-------------------------|
| Agents CLI 1.16| agents-cli deploy            | --agent-identity,       |
|                |   -d agent_runtime           | --min-instances 0,      |
|                |                              | --cpu 1 --memory 4Gi,   |
|                |                              | --concurrency 8, --key, |
|                |                              | --dry-run, --status     |
| ADK CLI 2.15.1 | adk deploy agent_engine      | Legacy command name!    |
|                |   --project --region         | Reads .agent_engine_    |
|                |   --agent_engine_id (update) | config.json; staging_   |
|                |                              | bucket deprecated       |
| Python SDK 2.10| client.runtimes.create(...)  | Replaces legacy         |
|                | (agentplatform.Client)       | client.agent_engines;   |
|                |                              | full CMEK/PSC-I control |

## 2. Scaling, Concurrency & Resource Levers (Resource Controls: Preview)
| Knob                  | Valid Range / Values| API Default | Exam Impact  |
|-----------------------|---------------------|-------------|--------------|
| min_instances         | 0..75               | 1 (CLI: 0)  | 0=$0 idle;   |
|                       |                     |             | 1=~0.4s warm |
| max_instances         | 1..1000 (100 PSC-I) | 100         | Budget/loop  |
|                       |                     |             | blast cap    |
| container_concurrency | int (rec: 2*cpu+1;  | 9 (CLI: 8)  | Async ADK:   |
|                       | ADK async: 18 or 36)|             | high -> OOM  |
| resource_limits       | cpu 1/2/4/6/8;      | 4 vCPU,     | Right-size   |
|                       | mem 1Gi..32Gi       | 4Gi RAM     | 2c/4Gi cuts  |
| keep_alive_probe      | 900..3600s (Preview)| off (15m)   | Bills full   |
|                       |                     |             | CPU while up |
- Pricing: Compute $0.085/vCPU-hr | Memory $0.009/GiB-hr | Store $0.30/GiB.
- Quotas (per region): 90 QPM query/streamQuery, 10 writes/min, 100 agents.

## 3. Built-In Services, Querying, PSC-I & CMEK
- Zero boilerplate: Agent Runtime injects GOOGLE_CLOUD_AGENT_ENGINE_ID so
  AdkApp / adk api_server auto-wire VertexAiSessionService & Memory Bank.
- Default Agent Identity roles: agentDefaultAccess + agentContextEditor.
- Query REST: POST .../reasoningEngines/{id}:streamQuery?alt=sse (15m max;
  use run_query_job up to 7d). Check camelCase errorCode after HTTP 200 OK!
- PSC-I: private egress to VPC/Cloud SQL via /28 subnet + Network Attach +
  DNS peering (immutable on create; caps max_instances at 100).
- CMEK: encryption_spec.kms_key_name (regional ONLY; immutable on create).

## 4. Lifecycle: Update In Place vs Delete (?force=true)
| Action          | Resource ID| Agent Identity| Sessions & Memory Bank |
|-----------------|------------|---------------|------------------------|
| Update in place | SAME ID    | Preserved     | Preserved              |
| Delete (?force) | Destroyed  | Invalidated   | Destroyed ($0.00/hr)   |
| Immutable fields| identity_type, encryption_spec (CMEK), psc_interface  |

## 5. Four Named Section 4.2 Exam Traps
1. Idle min_instances & keep_alive_probe cost creep: API default is min=1
   (4 vCPU/4Gi = $0.376/hr = $274.48/mo if continuously billed) and
   keep_alive_probe bills full CPU. Set min_instances=0 for dev/spiky apps!
2. Two-step secret_env with AGENT_IDENTITY: SPIFFE principal exists only
   after create. Create without secrets -> grant secretAccessor on that
   secret to principal://<effectiveIdentity> -> update in place with secret.
3. Delete vs Update wipes state & identity: Deleting (?force=true) destroys
   Sessions, Memory Bank, and SPIFFE identity. Use client.runtimes.update
   or adk deploy agent_engine --agent_engine_id to preserve state & IAM.
4. Custom runtime on location="global" or CMEK on us/eu: Custom agents
   cannot deploy to global (only standalone Sessions/Memory Bank use it),
   and CMEK requires a single region (rejected on global AND us/eu).
