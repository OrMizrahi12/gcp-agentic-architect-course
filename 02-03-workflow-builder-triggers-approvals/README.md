# Lesson 2.3 — Workflow Builder: triggers, steps and approvals

This folder contains the standalone lab kit for **Lesson 2.3: Workflow Builder: triggers, steps and approvals** in the *Google Cloud Certified Professional Agentic Architect* course (**Exam Section 1.1**).

Using the **Kestrel Couriers** employee delay-refund workflow (`kestrel_employee_delay_refund`, `11/100` nodes, RFC 2606 `@kestrel.example` principals), this kit lets you verify every Workflow Builder trigger rule, flow-control branch, human-in-the-loop (HITL) approval pause, connector action dependency, MCP / existing ADK & A2A integration pattern, and four-way orchestration choice completely offline (`$0.00/hr`, Python 3.12+ standard library only):

1. **Three trigger modes & canvas rules:** Dispatch **Manual** (`@kestrel_employee_delay_refund` + required `claim_batch_id`), **Schedule** (multi-region `us`/`eu` only, 14-day author credential refresh, up to 5-minute latency, mandatory HITL pause on external actions), and **Event** (`Jira Cloud` `App event` polling up to 10 minutes, filters required, no auto-retry on failed runs). Verify that automated Schedule and Event runs appear under **Agents → Runs** rather than **Chats**, and that **Conversational designer** cannot add HITL approvals, Event triggers, or Data filtering (add them on **Editor canvas**).
2. **Flow control (`Filter`, `Loop`, `Condition`) & HITL (`Approval`, `Request info`):** Run `step flow` to see `CLM-203` (`8h < 24h`) filtered out, `CLM-201` (`$35 <= $50`) complete automatically (`writes=1`), and `CLM-202` (`$140 > $50`) pause in **`Needs Review`** (`writes=0`). Then run `step approval` to compare `Reject` (`writes=0`), `Approve` → `Request info` (`CC-OPS-14`) → `KSL-4192` (`COMPLETED`, `writes=1`), and the live **`ENTITY_NOT_FOUND`** trap when `Add Or Update Data` is enabled without `Search For Data`.
3. **Deterministic MCP steps & context-isolated Existing ADK/A2A agents:** Run `step integrate` to trace deterministic `kestrel-carrier-mcp:fetch_delay_proof` (`HUB-MEM-42H`) versus dynamic Gemini Agent `Tools & Integrations` (up to 100 servers), followed by `kestrel_customs_policy_a2a` (dynamic latest live version, strict context isolation via `${step_name.output}` prompt vars, native **`A2A input-required` / `ADK RequestInput`** pause in `Needs Review`, and resumption on `tsk-402` once `HS-8504.40` is supplied; user OAuth requires authenticating first and starting a fresh run).
4. **Four-way orchestration selector & three Module 2 exam traps:** Run `step traps` and inspect `wb-workflow-steps-card.md` to separate **Workflow Builder** (internal employee workflows in Gemini Enterprise), **CX Agent Studio** (`pages`, `transition routes`, `event handlers` until `END_SESSION`), **Application Integration** (SaaS iPaaS, schema mapping, 31-day `Suspend`), **Cloud Workflows** (regional YAML/JSON GCP & HTTP APIs up to 1 year), and **ADK Graph** (parallel fan-out, deep trees, custom VPC code).

All Workflow Builder quotas, trigger constraints, connector action rules, MCP/existing-agent behaviors, and look-alike service boundaries were verified against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_refund_workflow_spec.json`](kestrel_refund_workflow_spec.json) — Complete Kestrel employee delay-refund Workflow Builder blueprint (`11/100` nodes) with all 3 triggers, structured JSON `Gemini Agent`, `Filter`, `Loop` (`For each`), deterministic MCP step, context-isolated Existing ADK/A2A agent step, `Condition` (`<= $50` vs `> $50`), HITL `Approval` + `Request info`, and guarded `Search For Data` + `Add Or Update Data` actions.
- [`wb_workflow_sim.py`](wb_workflow_sim.py) — Zero-dependency stdlib Python CLI (`--step triggers | flow | approval | integrate | traps | all`) simulating all 3 triggers, `$35` auto vs `$140` `Needs Review`, Approve/Reject + `Request info` + live `ENTITY_NOT_FOUND` trap, deterministic MCP + ADK/A2A clarifying pause/resume (`tsk-402`), and the 4-way selector.
- [`test_wb_workflow.py`](test_wb_workflow.py) — 9 automated unit tests verifying blueprint completeness, trigger dispatch, flow branching, HITL approval & `ENTITY_NOT_FOUND` guardrails, MCP & context-isolated ADK/A2A pause/resume, 4-way selector, formatting bounds (`<= 76` cols), and cleanup dry-run.
- [`wb-workflow-steps-card.md`](wb-workflow-steps-card.md) — One-page Exam Section `1.1` quick-reference card covering the 3 triggers, 6 step categories & canvas limits, `Search For Data` vs `Add Or Update Data`, the 4-way selector, and all 3 named Module 2 exam traps.
- [`cleanup.sh`](cleanup.sh) — Safe local cache teardown helper (`--dry-run` default; `--apply` cleans `./__pycache__` and `./.pytest_cache`) plus `Version history -> Actions -> Turn off` guidance confirming `$0.00/hr` idle cost.

## Quick start (100% offline, `$0.00/hr`)

```bash
# 1. Run all 9 automated unit tests (Python 3.12+, zero external packages)
python3 -m unittest -v test_wb_workflow.py
# Or with pytest:
uv run --with pytest pytest -q test_wb_workflow.py

# 2. Walk every lesson step in order
python3 wb_workflow_sim.py --step triggers
python3 wb_workflow_sim.py --step flow
python3 wb_workflow_sim.py --step approval
python3 wb_workflow_sim.py --step integrate
python3 wb_workflow_sim.py --step traps

# 3. Preview clean teardown ($0.00/hr idle)
./cleanup.sh --dry-run
```

## Optional live Gemini Enterprise teardown

If you created and turned on a test workflow inside Gemini Enterprise Workflow Builder while following this lesson:

1. Open your workflow in the Gemini Enterprise web app.
2. Open **Version history → Actions → Turn off** (this removes active schedules and event triggers immediately while letting in-progress runs finish).
3. Delete any temporary draft workflow from the Agent Gallery if no longer needed.

## Official documentation (verified 2026-11-26)

- **Workflow Builder overview:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder
- **Workflows (triggers, variables, Search vs Add/Update, Action dependency):** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/workflows
- **Create workflows:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/create-workflows
- **Set up event triggers:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/configure-event-trigger
- **Flow control steps:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/flow-control-steps
- **Human in the loop steps (`Approval` & `Request info`):** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/use-hitl-steps
- **Connect MCP servers:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/connect-mcp-servers
- **Add an existing agent step (ADK & A2A):** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/add-existing-agents
- **View workflow runs (`Agents -> Runs`):** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/workflow-runs
- **Publish & turn off workflows:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/publish-workflows
- **Quotas and limits (nodes, depth, schedules):** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/quotas-and-limits
- **Known issues:** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/known-issues
- **CX Agent Studio flow-based agents:** https://docs.cloud.google.com/gemini-enterprise-cx/cx-agent-studio/flow
- **Application Integration overview:** https://docs.cloud.google.com/application-integration/docs/overview
- **Cloud Workflows overview:** https://docs.cloud.google.com/workflows/docs/overview
- **ADK Graph workflows:** https://adk.dev/graphs/
