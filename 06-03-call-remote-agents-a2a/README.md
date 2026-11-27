# Lesson 6.3 — Call Remote Agents: A2A in ADK and on Agent Runtime

This folder contains the complete Kestrel Couriers remote A2A lab (`Dispatch` coordinator + `Claims Specialist` service), dynamic OAuth 2.0 / OIDC `httpx.Auth` handlers, Agent Runtime deployment & least-privilege caller IAM script, live `403`/`200` & opacity verifier, 7 unit/integration tests, clean teardown script, and Exam Section `3.3` architecture card for **Lesson 6.3: Call remote agents: A2A in ADK and on Agent Runtime** in the *Google Cloud Certified Professional Agentic Architect* course.

All A2A v1.0 paths, Agent Runtime endpoints (`.../reasoningEngines/{id}/a2a/v1/card`), IAM caller permissions (`aiplatform.reasoningEngines.query` + `.get`, `roles/run.invoker`, `roles/agentregistry.viewer`), ADK `2.15.1` APIs (`RemoteA2aAgent`, `a2a_client_factory`, `use_legacy=False`, `AgentTool`, `.clone()`, `AgentRegistry.get_remote_a2a_agent()`), and package versions (`google-adk[a2a]==2.15.1`, `google-cloud-agentplatform==2.10.0`, `a2a-sdk==1.3.1`) were verified against official public documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_remote_a2a/dispatch_coordinator/agent.py`](kestrel_remote_a2a/dispatch_coordinator/agent.py) — ADK `2.15.1` `Dispatch` coordinator wiring `RemoteA2aAgent` with `ClientFactory` (`HTTP+JSON` + `JSON-RPC`), `use_legacy=False` (streaming reliability extension), both `sub_agents=[...]` and `tools=[AgentTool(...)]` attachment patterns, `AgentRegistry.get_remote_a2a_agent()`, and the 3-way `select_integration_pattern()` classifier.
- [`kestrel_remote_a2a/dispatch_coordinator/auth.py`](kestrel_remote_a2a/dispatch_coordinator/auth.py) — Dynamic `httpx.Auth` handlers: `GoogleBearerAuth` (refreshing ADC OAuth 2.0 tokens with `cloud-platform` scope + `X-Goog-User-Project` for Agent Runtime `*.googleapis.com`) and `CloudRunOidcAuth` (fetching Google OIDC ID tokens with `aud = service URL` for private Cloud Run `*.run.app`), plus `classify_endpoint_auth()`.
- [`kestrel_remote_a2a/remote_claims_service/agent.py`](kestrel_remote_a2a/remote_claims_service/agent.py) — Deployable Kestrel Claims Specialist ADK `2.15.1` agent (`gemini-3.8-flash` `root_agent` plus a `$0.00` deterministic local-parity agent that proves two-way `session.state` opacity).
- [`kestrel_remote_a2a/remote_claims_service/a2a_app.py`](kestrel_remote_a2a/remote_claims_service/a2a_app.py) — Agent Runtime `A2aAgent` wrapper (`HTTP+JSON v1.0` + ADK `A2aAgentExecutor`, `IdentityType.AGENT_IDENTITY`, and multi-instance `task_store_builder` guidance) plus a local `127.0.0.1:8002` `to_a2a()` ASGI server with an IAM-style `403`/`200` bearer gate.
- [`kestrel_remote_a2a/remote_claims_service/deploy_a2a_runtime.sh`](kestrel_remote_a2a/remote_claims_service/deploy_a2a_runtime.sh) — Idempotent workflow (`--step deploy | grant | verify | cleanup | all`, `--dry-run`, `--local-parity`) deploying Claims to Agent Runtime, probing `401 | 200` on `.../a2a/v1/card`, creating custom role `kestrelAgentInvoker` (`aiplatform.reasoningEngines.query` + `.get`), and binding it at target ReasoningEngine resource scope.
- [`kestrel_remote_a2a/remote_claims_service/requirements.txt`](kestrel_remote_a2a/remote_claims_service/requirements.txt) — Pinned dependency specification for Agent Runtime packaging.
- [`kestrel_remote_a2a/verify_remote_a2a.py`](kestrel_remote_a2a/verify_remote_a2a.py) — Live verification harness (`--local-test`, `--live --card-url ...`, `--decision-matrix`) proving ungranted `403 DENIED`, `GoogleBearerAuth` `200 OK` with 3 per-request headers, `KST-CLM-209 APPROVED $68`, `leaked=False / isolated` opacity, `sub_agents + AgentTool` wiring, and `6/6` Local Sub-Agent vs MCP vs A2A scenarios.
- [`kestrel_remote_a2a/test_remote_a2a_lab.py`](kestrel_remote_a2a/test_remote_a2a_lab.py) — 7 unit and live-wire integration tests covering claim adjudication, Agent Runtime URLs & endpoint auth classification, dynamic OAuth/OIDC refresh, 6-scenario 3-way matrix, ADK `RemoteA2aAgent` + `.clone()` wiring, live `403`/`200` & state opacity, and syntax/dry-run hygiene.
- [`kestrel_remote_a2a/mcp-vs-a2a-vs-subagent-card.md`](kestrel_remote_a2a/mcp-vs-a2a-vs-subagent-card.md) — Exam Section `3.3` reference card: 3-way Local Sub-Agent vs MCP vs A2A decision matrix, Agent Runtime vs Cloud Run IAM/token matrix, and four named exam traps.
- [`kestrel_remote_a2a/cleanup.sh`](kestrel_remote_a2a/cleanup.sh) — Safe teardown script (`--dry-run` default, `--apply` to revoke the resource-level IAM binding first so no orphan grants remain, delete the ReasoningEngine with `?force=true`, stop local port `8002`, and confirm `$0.00/hr` idle).

## Quick start (local parity, `$0.00/hr`)

```bash
cd kestrel_remote_a2a

# 1. Run the live local A2A verification & 6-scenario 3-way matrix
uv run --with "google-adk[a2a]==2.15.1" \
  python3 verify_remote_a2a.py --local-test --decision-matrix

# 2. Run all 7 unit & live-wire tests (or bare python3 -B for the 5 stdlib tests)
uv run --with "google-adk[a2a]==2.15.1" \
  python3 -B test_remote_a2a_lab.py -v

# 3. Preview Agent Runtime deploy, least-privilege IAM grant, and teardown
./remote_claims_service/deploy_a2a_runtime.sh --step all --dry-run
./cleanup.sh --dry-run
```

## Deploying live on Google Cloud (Agent Runtime)

Set `GOOGLE_CLOUD_PROJECT`, `AGENT_RUNTIME_LOCATION` (e.g., `us-central1`), and `STAGING_BUCKET` (a GCS bucket you own), then run:

```bash
cd kestrel_remote_a2a

# 1. Deploy Claims Specialist as an A2A v1.0 Agent Runtime service
./remote_claims_service/deploy_a2a_runtime.sh --step deploy

# 2. Create custom role kestrelAgentInvoker & bind at resource scope
./remote_claims_service/deploy_a2a_runtime.sh --step grant

# 3. Verify live authenticated card & A2A call
./remote_claims_service/deploy_a2a_runtime.sh --step verify

# 4. Mandatory teardown to $0.00/hr idle (revokes IAM before deleting engine)
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & cleanup

- **Local parity (`--local-test` / unit tests):** `$0.00/hr` (local `127.0.0.1:8002` ASGI server, zero cloud resources).
- **Live Agent Runtime deploy (`min_instances=1`):** Billed per active vCPU/memory second while deployed. Always run `./cleanup.sh --apply` immediately after testing to revoke the resource-level IAM binding and delete the ReasoningEngine back to `$0.00/hr` idle.

## Official documentation (verified 2026-11-26)

- **ADK A2A Consuming Quickstart (`RemoteA2aAgent`):** https://adk.dev/a2a/quickstart-consuming/
- **ADK A2A Intro (Local Sub-Agent vs A2A):** https://adk.dev/a2a/intro/
- **ADK A2A Streaming Reliability Extension (`use_legacy=False`):** https://adk.dev/a2a/a2a-extension/
- **ADK Agent Registry Integration:** https://adk.dev/integrations/agent-registry/
- **Create an A2A Agent on Agent Runtime:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/runtime/create-an-a2a-agent
- **Use an A2A Agent on Agent Runtime (`/a2a/v1/card`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/use-an-a2a-agent
- **Agent Identity & Least-Privilege Caller IAM:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-identity
- **Resolve Endpoints & Build Orchestrators (OAuth 2.0 vs OIDC):** https://docs.cloud.google.com/agent-registry/resolve-endpoints-and-build-orchestrators
- **Cloud Run Service-to-Service Auth:** https://docs.cloud.google.com/run/docs/authenticating/service-to-service
- **A2A and MCP (Horizontal vs Vertical Protocols):** https://a2a-protocol.org/latest/topics/a2a-and-mcp/
