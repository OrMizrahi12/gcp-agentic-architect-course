# Lesson 9.10 — Human in the loop

This folder contains the standalone Kestrel Couriers Human-in-the-Loop (HITL) workbench built on `google-adk==2.15.1` (`$0.00/hr` local deterministic execution), the Exam Section `5.2` pro-code & low-code approval map reference card, local cleanup script, and automated 9-test suite for **Lesson 9.10: Human in the loop** in the *Google Cloud Certified Professional Agentic Architect* course.

Every ADK tool confirmation signature (`FunctionTool(..., require_confirmation=...)`, `ToolContext.request_confirmation(hint=..., payload=...)`, `ToolContext.tool_confirmation`, `adk_request_confirmation`), `ResumabilityConfig(is_resumable=True)` checkpoint and at-least-once resume contract, ADK `2.15.1` `google.adk.workflow` `@node` generator `RequestInput` pause/resume behavior (`adk_request_input`, zero LLM calls, `0` upstream re-runs, no `HumanInputNode` class in `2.15.1`), A2A `TASK_STATE_INPUT_REQUIRED` task-state mapping, and Google Cloud low-code/workflow approval surface (**Application Integration** `Approval`/`Suspend` tasks, **Cloud Workflows** `events.create_callback_endpoint` + `events.await_callback`, **Gemini Enterprise Workflow Builder** `Approval`/`Request info`, and **Customer Engagement Suite CX Agent Studio** `end_session(session_escalated=True)` + Guardrails / Handoff rules / `before_tool_callback`) was verified live against official Google Cloud and ADK documentation and the installed `google-adk==2.15.1` package on **November 26, 2026**.

## Files in this kit

- [`adk_hitl_tools.py`](adk_hitl_tools.py) — Tiered `google-adk==2.15.1` tools (`lookup_parcel` read-only, `issue_delay_credit` guarded by `needs_manager_approval` `> $50` with `idempotency_key`, `cancel_priority_shipment` with unconditional confirmation & custom `ToolContext.request_confirmation(hint=..., payload=...)` audit metadata), `build_kestrel_hitl_app()` with `ResumabilityConfig(is_resumable=True)`, and `build_customs_override_workflow()` (`@node` generator yielding `RequestInput` validated with `CustomsOverrideDecision`).
- [`workflow_hitl_demo.py`](workflow_hitl_demo.py) — Runnable CLI (`--step tool | workflow | lowcode | audit | all`) driving live ADK `2.15.1` `Runner` pause/resume loops (using a deterministic local `$0.00` `BaseLlm`), live `@node` `RequestInput` pause & fresh-`Runner` resume (`upstream_reruns=0`), the 6-surface Pro-Code & Low-Code Approval Map, and the Section `5.2` Anti-Pattern Auditor (plus a zero-dependency stdlib fallback when `google-adk` is not installed).
- [`hitl-approval-map-card.md`](hitl-approval-map-card.md) — One-page Exam Section `5.2` quick-reference card covering all pro-code and low-code Google Cloud approval surfaces, ADK `2.15.1` tool confirmation and resumability rules (including the documented `DatabaseSessionService`/`VertexAiSessionService` limitation), and four named exam traps.
- [`cleanup.sh`](cleanup.sh) — `--dry-run` (default) / `--apply` local teardown script removing Python/pytest cache directories and confirming `$0.00/hr` idle cloud cost.
- [`test_hitl_lab.py`](test_hitl_lab.py) — 9 automated unit tests validating the `$50` predicate threshold and credit idempotency, 6-surface approval map completeness, Section `5.2` anti-pattern auditor, live ADK `2.15.1` `FunctionTool(require_confirmation=...)` & `ResumabilityConfig(is_resumable=True)`, `$35` auto-approval vs `$185` zero-write pause/approve/reject safety, unconditional & custom-payload `cancel_priority_shipment`, `@node` `RequestInput` pause & fresh-`Runner` zero-upstream-rerun resume, syntax/width bounds (`<= 76` cols), and hygiene.

## Quick start (local, `$0.00`)

Run live against `google-adk==2.15.1` with `uv` (no cloud project, credentials, or paid LLM calls required):

```bash
# 1. Run Step 1: Tiered ADK 2.15.1 tool confirmation ($35 auto vs $185 pause/approve/reject + audit cancel)
uv run --with "google-adk==2.15.1" python3 workflow_hitl_demo.py --step tool

# 2. Run Step 2: ADK 2.15.1 @node RequestInput workflow pause/resume (0 upstream re-runs) & A2A state
uv run --with "google-adk==2.15.1" python3 workflow_hitl_demo.py --step workflow

# 3. Run Step 3: 6-surface Pro-Code & Low-Code Approval Map
uv run --with "google-adk==2.15.1" python3 workflow_hitl_demo.py --step lowcode

# 4. Run Step 4: Exam Section 5.2 HITL Anti-Pattern Auditor (broken vs hardened config)
uv run --with "google-adk==2.15.1" python3 workflow_hitl_demo.py --step audit

# 5. Review the Exam Section 5.2 reference card (4 named traps at lines 44-55)
cat hitl-approval-map-card.md

# 6. Run the full 9-test suite against live google-adk==2.15.1
uv run --with "google-adk==2.15.1" --with pytest pytest -v

# 7. Preview local cleanup ($0.00/hr idle)
bash cleanup.sh --dry-run
```

Standard library fallback (runs domain logic, low-code map, auditor, and 4 stdlib unit tests without installing `google-adk`):

```bash
python3 workflow_hitl_demo.py --step all
python3 -B -m unittest discover -v
```

## Cost & cleanup

- **Local execution cost:** `$0.00` (100% local deterministic execution; zero cloud APIs or paid LLM calls invoked).
- **Idle cloud cost:** `$0.00/hr` (no Google Cloud resources provisioned).
- Run `bash cleanup.sh --apply` to remove local `__pycache__` and `.pytest_cache` directories.

## Official documentation (verified 2026-11-26)

- **ADK — Action Confirmations (Tool Confirmation):** https://adk.dev/tools-custom/confirmation/
- **ADK — Resume Agents (`ResumabilityConfig`):** https://adk.dev/runtime/resume/
- **ADK — Graphs Human Input (`RequestInput`):** https://adk.dev/graphs/human-input/
- **A2A Protocol — Life of a Task (`TASK_STATE_INPUT_REQUIRED`):** https://a2a-protocol.org/latest/topics/life-of-a-task/
- **Application Integration — Approval Task:** https://docs.cloud.google.com/application-integration/docs/configure-approval-task
- **Application Integration — Suspend Task:** https://docs.cloud.google.com/application-integration/docs/configure-suspend-task
- **Cloud Workflows — Wait Using Callbacks:** https://docs.cloud.google.com/workflows/docs/creating-callback-endpoints
- **Gemini Enterprise Workflow Builder — Use HITL Steps:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/use-hitl-steps
- **Customer Engagement Suite (CX Agent Studio) — System Tools, Guardrails & Handoff:** https://docs.cloud.google.com/gemini-enterprise-cx/cx-agent-studio/tool/system
