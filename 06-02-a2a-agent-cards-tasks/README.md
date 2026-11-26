# Lesson 6.2 — A2A: Agent Cards and Tasks

This folder contains the local A2A v1.0 & ADK `2.15.1` Claims Specialist server, live HTTP/SSE lifecycle tracer, unit tests, clean shutdown script, and Section `3.3` exam reference card for **Lesson 6.2: A2A: agent cards and tasks** in the *Google Cloud Certified Professional Agentic Architect* course.

All A2A v1.0 specification paths, protocol bindings, task states, ADK `2.15.1` APIs (`to_a2a()`, `A2aAgentExecutor`, `ExecuteInterceptor`, `LongRunningFunctionTool`), and PyPI package versions (`google-adk[a2a]==2.15.1`, `a2a-sdk==1.3.1`) were verified against official public documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_a2a_cards_tasks/kestrel_claims_a2a/agent.py`](kestrel_a2a_cards_tasks/kestrel_claims_a2a/agent.py) — Kestrel Claims Specialist ADK `2.15.1` agent with pure domain helpers (`extract_claim_fields`, `request_claim_verification`, `adjudicate_delay_claim`), a `gemini-3.8-flash` `root_agent` using `LongRunningFunctionTool`, and a deterministic `KestrelClaimsFlowAgent(BaseAgent)` exercising ADK's real `long_running_tool_ids` and `EventActions` pipeline locally at `$0.00`.
- [`kestrel_a2a_cards_tasks/kestrel_claims_a2a/server.py`](kestrel_a2a_cards_tasks/kestrel_claims_a2a/server.py) — Explicit A2A v1.0 `AgentCard` (`build_claims_agent_card`, `build_extended_agent_card`), `ExecuteInterceptor` (`attach_structured_artifact_part`) emitting `claim_decision.json` as a typed `Part(data=...)`, and `create_a2a_app()` / `a2a_app` built with ADK's `to_a2a()`.
- [`kestrel_a2a_cards_tasks/trace_a2a_lifecycle.py`](kestrel_a2a_cards_tasks/trace_a2a_lifecycle.py) — Live A2A v1.0 HTTP/SSE client (`--card`, `--task-lifecycle`, `--all`, `--local-executor`, `--url`) verifying `GET /.well-known/agent-card.json -> HTTP 200`, legacy `GET /.well-known/agent.json -> HTTP 404`, `SUBMITTED -> WORKING -> TASK_STATE_INPUT_REQUIRED`, resuming on the same `taskId` and `contextId` to `TASK_STATE_COMPLETED` + `claim_decision.json` (`$68.00`), terminal rejection (`-32004 UNSUPPORTED_OPERATION`), and follow-up task creation in the same `contextId` via `referenceTaskIds`.
- [`kestrel_a2a_cards_tasks/test_a2a_cards_tasks.py`](kestrel_a2a_cards_tasks/test_a2a_cards_tasks.py) — 11 unit and integration tests covering domain logic, v1.0 Agent Card discovery (`200` vs `404`), extended card, `input-required -> completed` continuity, `-32004` terminal immutability, and auto-generated cards.
- [`kestrel_a2a_cards_tasks/a2a-cards-and-tasks-card.md`](kestrel_a2a_cards_tasks/a2a-cards-and-tasks-card.md) — Concise Exam Section `3.3` reference card covering A2A v1.0 Agent Card discovery, Core Objects, the 8-state Task State Machine, SSE vs Push Notifications, Opaque Execution, vertical MCP vs horizontal A2A, and four named exam traps.
- [`kestrel_a2a_cards_tasks/cleanup.sh`](kestrel_a2a_cards_tasks/cleanup.sh) — Safe teardown script (`--dry-run` default, `--apply` to stop the local `uvicorn` process on port `8001` and remove `.a2a_server.pid`, confirming `0` cloud resources and `$0.00/hr` idle).

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_a2a_cards_tasks

# 1. Inspect the A2A v1.0 Agent Card in-process (200 vs legacy 404)
uv run --with "google-adk[a2a]==2.15.1" \
  python3 trace_a2a_lifecycle.py --card --local-executor

# 2. Launch the live local A2A uvicorn server on 127.0.0.1:8001
uv run --with "google-adk[a2a]==2.15.1" \
  uvicorn kestrel_claims_a2a.server:a2a_app --host 127.0.0.1 --port 8001 &
echo $! > .a2a_server.pid

# 3. Verify discovery and trace the full task lifecycle over real HTTP/SSE
curl -s http://127.0.0.1:8001/.well-known/agent-card.json | head -c 120; echo
uv run --with "google-adk[a2a]==2.15.1" \
  python3 trace_a2a_lifecycle.py --all --url http://127.0.0.1:8001

# 4. Run all 11 unit & live integration tests
uv run --with "google-adk[a2a]==2.15.1" python3 test_a2a_cards_tasks.py -v

# 5. Clean shutdown (preview first, then apply)
./cleanup.sh --dry-run
./cleanup.sh --apply
```

To run with the live Gemini `3.8 Flash` `root_agent` instead of the deterministic local flow agent, set `GOOGLE_API_KEY` (or Vertex AI environment variables) and start `uvicorn` with `KESTREL_A2A_MODE=llm`.

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (local Starlette/uvicorn server on `127.0.0.1:8001`, zero Google Cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh --apply` to terminate the local server on port `8001` and remove `.a2a_server.pid`.

## Official documentation (verified 2026-11-26)

- **A2A Protocol Specification (v1.0.0):** https://a2a-protocol.org/latest/specification/
- **What's New in A2A v1.0:** https://a2a-protocol.org/latest/whats-new-v1/
- **Agent Discovery in A2A (RFC 8615 & Extended Agent Cards):** https://a2a-protocol.org/latest/topics/agent-discovery/
- **Life of a Task (Interrupted & Terminal States):** https://a2a-protocol.org/latest/topics/life-of-a-task/
- **Streaming (SSE) & Push Notifications:** https://a2a-protocol.org/latest/topics/streaming-and-async/
- **A2A and MCP (Horizontal vs Vertical Protocols):** https://a2a-protocol.org/latest/topics/a2a-and-mcp/
- **ADK A2A Introduction & Exposing Quickstart:** https://adk.dev/a2a/quickstart-exposing/
- **ADK A2A Consuming Quickstart:** https://adk.dev/a2a/quickstart-consuming/
- **Vertex AI Agent Engine / Agent Platform A2A Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/agent-engine/develop/a2a
