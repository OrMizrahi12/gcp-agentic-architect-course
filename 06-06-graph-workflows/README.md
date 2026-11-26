# Lesson 6.6 — Graph Workflows: Routes, Fan-Out and Join

This folder contains the local ADK `2.15.1` Kestrel Couriers claims escalation graph lab, live trace runner, unit test suite, safe cleanup script, and Exam Section `3.3` decision card for **Lesson 6.6: Graph workflows: routes, fan-out and join** in the *Google Cloud Certified Professional Agentic Architect* course.

All ADK 2.0 graph workflow APIs (`Workflow`, `@node`, `RetryConfig`, `JoinNode`, `Event(route=..., output=..., state=...)`, `DEFAULT_ROUTE`, `RequestInput`, `NodeInterruptedError`), template-agent deprecation notes, and Agent Runtime `LanggraphAgent` guidance were verified against official public documentation and `google-adk==2.15.1` source on **November 26, 2026**.

## Files in this kit

- [`kestrel_graph_workflow/kestrel_graph/__init__.py`](kestrel_graph_workflow/kestrel_graph/__init__.py) — Package export (`root_agent`, `build_claims_workflow`).
- [`kestrel_graph_workflow/kestrel_graph/workflow.py`](kestrel_graph_workflow/kestrel_graph/workflow.py) — Runnable `google-adk==2.15.1` Kestrel Claims Escalation `Workflow` graph:
  - `intake_node`: zero-LLM Pydantic `ClaimRequest` validation.
  - `(parcel_node, weather_node, policy_node)`: 3 concurrent async `@node` lookups with `RetryConfig(max_attempts=3)` and `timeout=5.0`.
  - `join_checks`: `JoinNode` fan-in barrier emitting `{node_name: output}`.
  - `risk_router`: deterministic Python router enforcing the `$50` auto-approve cap via `Event(route=..., output=..., state=...)` with `AUTO_APPROVE`, `SUPERVISOR_HITL`, `DENY_CLAIM`, and `DEFAULT_ROUTE -> manual_hold_node`.
  - `human_approval_node`: zero-LLM generator yielding `RequestInput(interrupt_id, message, payload, response_schema=SupervisorDecision)` (`adk_request_input`) with clean fresh-`Runner` rehydration (`rerun_on_resume=False`).
  - `synthesis_agent_node`: `Agent` (`LlmAgent`) on `gemini-3.8-flash` (`mode="single_turn"`, `input_schema=SupervisorDecision`) reading `{claim_evidence}` from session state.
- [`kestrel_graph_workflow/run_graph_demo.py`](kestrel_graph_workflow/run_graph_demo.py) — CLI trace runner (`--case low | high | deny | both`, `--local-test` or `--live-llm`) displaying per-node execution kind, route, state, wall-clock join timing (`~87 ms` vs `240 ms` sequential), HITL pause (`adk_request_input`), and fresh-`Runner` resume proof (`Upstream nodes re-run on resume: 0`).
- [`kestrel_graph_workflow/test_graph_workflow.py`](kestrel_graph_workflow/test_graph_workflow.py) — 7 unit tests against real `google-adk==2.15.1` proving live `LlmAgent` graph wiring, build-time unconditional-cycle rejection, unjoined-terminal `WorkflowConfigurationError`, parallel fan-out join speedup and `$35` auto-approve route, `$68` HITL pause and fresh-`Runner` resume with `0` upstream re-runs, `$25` deny route, syntax validation, and hygiene.
- [`kestrel_graph_workflow/graph-workflows-decision-card.md`](kestrel_graph_workflow/graph-workflows-decision-card.md) — Exam Section `3.3` decision matrix comparing LLM Coordinators, Template Agents, ADK Graph Workflows, ADK Dynamic Workflows, and LangGraph on Agent Runtime, plus ADK 2.0 primitives quick-reference and four named exam traps.
- [`kestrel_graph_workflow/cleanup.sh`](kestrel_graph_workflow/cleanup.sh) — Safe local teardown script (`--dry-run` default, `--apply` removes `__pycache__` and `.adk` caches and confirms `0` cloud resources and `$0.00/hr` idle cost).

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_graph_workflow

# 1. Run the $35 auto-approve path (parallel fan-out + JoinNode + AUTO_APPROVE)
uv run --with "google-adk==2.15.1" python3 run_graph_demo.py --case low --local-test

# 2. Run the $68 human-in-the-loop escalation path (RequestInput pause + fresh-Runner resume)
uv run --with "google-adk==2.15.1" python3 run_graph_demo.py --case high --local-test

# 3. Run the ineligible-parcel deny path or both low & high together
uv run --with "google-adk==2.15.1" python3 run_graph_demo.py --case deny --local-test
uv run --with "google-adk==2.15.1" python3 run_graph_demo.py --case both --local-test

# 4. Run all 7 real ADK 2.15.1 unit tests
uv run --with "google-adk==2.15.1" python3 -m unittest test_graph_workflow.py -v

# 5. Preview and run clean local teardown
./cleanup.sh --dry-run
./cleanup.sh --apply
```

To run the live `gemini-3.8-flash` `synthesis_agent_node` instead of `--local-test`, configure `GOOGLE_API_KEY` (or Vertex AI credentials) and pass `--live-llm`.

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (100% local ADK `2.15.1` lab; zero Google Cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh --apply` to remove local Python/ADK caches and confirm `$0.00/hr` idle cost.

## Official documentation (verified 2026-11-26)

- **ADK Graph-based Agent Workflows:** https://adk.dev/graphs/
- **ADK Build Graph Routes:** https://adk.dev/graphs/routes/
- **ADK Graph Data Handling:** https://adk.dev/graphs/data-handling/
- **ADK Human Input (`RequestInput`):** https://adk.dev/graphs/human-input/
- **ADK Dynamic Agent Workflows:** https://adk.dev/graphs/dynamic/
- **ADK Retries and Timeouts:** https://adk.dev/graphs/retry/
- **Agent Runtime — Create a LangGraph Agent:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/runtime/create-a-langgraph-agent
