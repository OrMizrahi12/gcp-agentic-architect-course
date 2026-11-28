# Agent Registry Catalog Card — Exam Section 3.2 & 5.1 (Verified 2026-11-26)

## 1. Resource Model: Writable Service -> 3 Read-Only Discovery Views (GA v1)

| Component | Manual Registration Flag Pair | Read-Only Collection | Searchable? |
|---|---|---|---|
| Agent | `--agent-spec-type=a2a-agent-card` | `agents/*` | Yes (`search`) |
| MCP Server | `--mcp-server-spec-type=tool-spec` | `mcpServers/*` | Yes (`search`) |
| Endpoint | `--endpoint-spec-type=no-spec` | `endpoints/*` | No (`list`) |

- Spec flag pairs are mutually exclusive on `services create`.
- Update or delete the writable `Service` resource; discovery views sync.
- Standalone skills are top-level `Skill` + `SkillRevision` resources (Preview).

## 2. Automatic Discovery vs Manual Registration

- **Auto-discovered** (inside governance project, or across a Preview
  management boundary): Agent Runtime (reads A2A Agent Card), Workspace &
  Gemini Enterprise agents, Google Cloud remote MCP servers (`global` ONLY!),
  Cloud Run (`--functional-type=agent --identity-type=agent-identity` or
  `--functional-type=mcp-server` services only), and GKE (`registry.gke.io`).
- **Manual (`Service`)**: Remote agents/MCP servers in other projects (no
  boundary), on-prem, external clouds, and ALL non-agent `Endpoint` URLs.

## 3. Four Identifier Layers (NEVER Mix Them!)

| Layer | Format | Used For |
|---|---|---|
| Registry URN | `urn:agent:...` / `urn:mcp:...` | Search & discovery ONLY |
| Resource Name | `projects/{n}/locations/{l}/...` | ADK, Gateway, IAP egress |
| Agent Principal | `principal://agents.global...` | IAM allow/deny & audit |
| Runtime Ref | `.../system/RuntimeReference` | Topology & egress match |

## 4. Three-Way Catalog Disambiguation (HUGE Exam Split!)

| Product | Stage | What It Catalogs | Primary Consumer |
|---|---|---|---|
| Skill Registry (L3.6) | Preview | `SKILL.md` ZIPs & revs | Coding agents / SkillToolset |
| Apigee API hub (L5.9) | GA | OpenAPI/REST/gRPC + Apigee | API teams / `ApiHubToolset` |
| Agent Registry (L5.10) | GA | Agents, MCP, Endpoints | ADK / Agent Gateway allowlist |

- Apigee API hub can auto-sync MCP-styled APIs into Agent Registry.

## 5. ADK 2.15.1 Dynamic Resolution & Least-Privilege IAM

```python
from google.adk.integrations.agent_registry import AgentRegistry
reg = AgentRegistry(project_id=project_id, location="us-central1")
mcp = reg.get_mcp_toolset(mcp_server_name=mcp_res)
mcp.tool_filter = ["lookup_customs_clearance"]  # BaseToolset attribute
sub = reg.get_remote_a2a_agent(agent_name=agent_res, httpx_client=client)
```

- Runtime agents get ONLY `roles/agentregistry.viewer` (read-only lookup).
- NEVER give agents `.editor` or `.admin`: they could alter `readOnlyHint`
  or enroll a malicious external server.
- Registry roles NEVER grant runtime invocation (`roles/run.invoker`,
  `roles/aiplatform.user`, or `roles/iap.egressor` are still required).
- Pricing: storage, registration, and search are **$0.00 Always**; only
  skill vulnerability scanning bills $8/1M input tokens starting 2027-01-01.

## 6. Four Named Section 3.2 / 5.1 Exam Traps

1. **Wrong Catalog Trap:** Picking Skill Registry (instruction packages) or
   Apigee API hub (REST API lifecycle) when the prompt asks for central
   discovery of A2A agents, MCP servers, and Agent Gateway allowlists.
2. **URN-in-IAM / Auto-Reg Trap:** Putting `urn:agent:...` into IAM/IAP
   policies (use `principal://` for callers, resource names for targets),
   or manually registering Agent Runtime agents that already auto-register.
3. **Regional Global-MCP & Endpoint-Search Trap:** Querying `us-central1`
   for auto-registered Google Cloud MCP servers (they live in `global`!),
   or trying `endpoints search` (endpoints only support `list --filter`).
4. **Over-Privileged / Missing Invoker Trap:** Granting `.admin`/`.editor`
   to an orchestrator instead of `roles/agentregistry.viewer`, or assuming
   `.viewer` alone authorizes calling the underlying Cloud Run/A2A endpoint.
