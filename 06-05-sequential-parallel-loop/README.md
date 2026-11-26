# Lesson 6.5 — Sequential, Parallel, and Loop Agents

This folder contains the local ADK `2.15.1` deterministic workflow agents lab, live trace runner, unit tests, safe cleanup script, and Exam Section `3.3` reference card for **Lesson 6.5: Sequential, parallel and loop agents** in the *Google Cloud Certified Professional Agentic Architect* course.

All ADK workflow APIs (`SequentialAgent`, `ParallelAgent`, `LoopAgent`, `output_key`, `{key}` / `{key?}`, `EventActions(escalate=True, skip_summarization=True)`), concurrency contracts, and ADK `2.x` deprecation notes were verified against official `adk.dev` documentation and `google-adk==2.15.1` source on **November 26, 2026**.

## Files in this kit

- [`kestrel_workflow_agents/kestrel_workflows/pipeline_demo.py`](kestrel_workflow_agents/kestrel_workflows/pipeline_demo.py) — Deterministic 3-stage `SequentialAgent` (`intake_parser` -> `policy_checker` -> `response_formatter`) chaining `parsed_case` -> `eligibility_verdict` -> `dispatch_reply` via `output_key` and `{key}` placeholders with zero router LLM calls (both live Gemini `3.8 Flash` / `3.5 Flash-Lite` and deterministic local `BaseAgent` runners).
- [`kestrel_workflow_agents/kestrel_workflows/parallel_fanout_demo.py`](kestrel_workflow_agents/kestrel_workflows/parallel_fanout_demo.py) — `ParallelAgent` (`parcel_tracker`, `hub_weather_checker`, `customs_checker`) wrapped inside an outer `SequentialAgent` join (`dispatch_synthesizer`) using distinct `output_key`s (`parcel_data`, `weather_data`, `customs_data`), plus `build_shared_key_collision_local()` proving the shared-key last-writer-wins race on `shared_lookup`.
- [`kestrel_workflow_agents/kestrel_workflows/refinement_loop_demo.py`](kestrel_workflow_agents/kestrel_workflows/refinement_loop_demo.py) — Bounded `LoopAgent([draft_reply_agent, compliance_critic], max_iterations=3)` using optional `{compliance_feedback?}` to prevent pass-1 `KeyError` and `approve_draft(tool_context)` setting `actions.escalate = True` and `skip_summarization = True`, covering both early exit (`iter 2/3`) and hard-cap stop (`iter 3/3`).
- [`kestrel_workflow_agents/run_workflow_demos.py`](kestrel_workflow_agents/run_workflow_demos.py) — CLI trace runner (`--demo sequential | parallel | loop | all`, `--deterministic-local` / `--live`) printing structured per-stage timing, output keys, and escalation flags.
- [`kestrel_workflow_agents/test_workflow_agents.py`](kestrel_workflow_agents/test_workflow_agents.py) — 11 unit and integration tests validating strict sequential ordering, parallel speedup and isolated branch history, shared-key overwrite race, `LoopAgent` default `max_iterations=None`, early escalation exit, hard cap termination, LLM wiring, syntax checks, and hygiene.
- [`kestrel_workflow_agents/workflow-agents-card.md`](kestrel_workflow_agents/workflow-agents-card.md) — Concise Exam Section `3.3` decision matrix contrasting `SequentialAgent`, `ParallelAgent`, `LoopAgent`, `LlmAgent` routers, and ADK `2.x` Graph Workflows, plus four named Section `3.3` exam traps.
- [`kestrel_workflow_agents/cleanup.sh`](kestrel_workflow_agents/cleanup.sh) — Safe local teardown script (`--dry-run` default, `--apply` removes `__pycache__` and verifies `0` cloud resources and `$0.00/hr` idle).

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_workflow_agents

# 1. Run each workflow pattern locally with real ADK 2.15.1 orchestration
uv run --with "google-adk==2.15.1" python3 run_workflow_demos.py --demo sequential --deterministic-local
uv run --with "google-adk==2.15.1" python3 run_workflow_demos.py --demo parallel --deterministic-local
uv run --with "google-adk==2.15.1" python3 run_workflow_demos.py --demo loop --deterministic-local

# 2. Run all three patterns together
uv run --with "google-adk==2.15.1" python3 run_workflow_demos.py --demo all --deterministic-local

# 3. Run all 11 unit tests
uv run --with "google-adk==2.15.1" python3 test_workflow_agents.py -v

# 4. Preview and run clean local teardown
./cleanup.sh --dry-run
./cleanup.sh --apply
```

To run the live Gemini `3.8 Flash` / `3.5 Flash-Lite` workflow builders instead of `--deterministic-local`, set `GOOGLE_API_KEY` (or Vertex AI environment variables) and pass `--live`.

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (100% local ADK `2.15.1` execution; zero Google Cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh --apply` to remove Python bytecode caches and confirm `$0.00/hr` idle cost.

## Official documentation (verified 2026-11-26)

- **ADK Workflow Agents Overview:** https://adk.dev/agents/workflow-agents/
- **ADK Sequential Agents:** https://adk.dev/agents/workflow-agents/sequential-agents/
- **ADK Parallel Agents:** https://adk.dev/agents/workflow-agents/parallel-agents/
- **ADK Loop Agents:** https://adk.dev/agents/workflow-agents/loop-agents/
- **ADK Multi-Agent Patterns:** https://adk.dev/workflows/patterns/
