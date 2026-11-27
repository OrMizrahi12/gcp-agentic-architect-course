# Section 3.3 Exam Card: Local Sub-Agent vs MCP vs A2A

## 1. Three-Way Architecture Decision Matrix

| Axis | Local Sub-Agent | MCP (`McpToolset`) | A2A (`RemoteA2aAgent`) |
|---|---|---|---|
| Target | In-process agent | Tool, API, DB | Remote peer agent |
| Owner | Same team/repo | Tool owner | Other team/org/stack |
| Axis | Internal module | Vertical (tool) | Horizontal (peer) |
| State | Shared session | Stateless call | Opaque (no state) |
| Hop | ~0 ms in-memory | 1 tool RPC | Net + Task lifecycle |
| Deploy | Coupled release | Tool server | Independent deploy |
| Turns | Native session | Structured call | `input-required` |
| ADK | `sub_agents`/Tool | `McpToolset` | `RemoteA2aAgent` |

Quick rule:
- Same team + shared `session.state` + zero hop -> Local Sub-Agent
- Agent calling a deterministic DB, API, or SaaS tool -> MCP
- Autonomous peer agent across team, org, or framework -> A2A

## 2. Agent Runtime vs Cloud Run A2A IAM & Auth Matrix

| Item | Agent Runtime (`reasoningEngines`) | Cloud Run (`*.run.app`) |
|---|---|---|
| Wrapper | `A2aAgent` (HTTP+JSON v1.0) | `to_a2a()` / `api_server` |
| Card | `.../reasoningEngines/{id}/a2a/v1/card` | `.../.well-known/` |
| Public? | NO (IAM-authenticated only) | Private by default |
| Token | OAuth 2.0 + `X-Goog-User-Project` | OIDC ID (`aud`=URL) |
| IAM | Custom `reasoningEngines.query`+`.get` | `roles/run.invoker` |
| Catalog | `roles/agentregistry.viewer` | `roles/agentregistry.viewer` |
| Scale | Persistent `task_store_builder` | External session/store |

Dynamic lookup (zero hardcoded URLs, L5.10):
  `AgentRegistry(project, location).get_remote_a2a_agent(...)`
Reuse one `RemoteA2aAgent` across two parents: call `.clone()`.

## 3. Four Named Section 3.3 Exam Traps

1. **MCP for autonomous peer delegation**: Wrapping a multi-turn partner
   agent as an MCP tool loses A2A discovery, `input-required` pauses, and
   task artifacts. MCP is for tools and data; A2A is for peer agents.
2. **Missing caller IAM or wrong token type**: Calling Agent Runtime A2A
   without `aiplatform.reasoningEngines.query` (or Cloud Run A2A without
   `roles/run.invoker` + OIDC ID token) hits 401/403. Never grant
   project-wide `roles/aiplatform.user` to an Agent Identity.
3. **Assuming shared `session.state` across A2A**: `RemoteA2aAgent` runs
   across an opaque boundary; caller state never crosses the wire, and
   ADK ignores remote `state_delta` writes. Pass needed facts in content.
4. **Hardcoding `/.well-known/agent-card.json` on Agent Runtime**: Agent
   Runtime serves authenticated cards at `.../a2a/v1/card` over HTTP+JSON
   v1.0, not a public card, and Agent Registry viewer grants discovery
   only, never runtime invocation.
