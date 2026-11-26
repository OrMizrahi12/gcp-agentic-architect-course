# Lesson 6.4 — Handoffs: Transfer, Agent Tools, and Collaborative Modes

This folder contains the local `google-adk==2.15.1` Kestrel Couriers `KC-88412` handoffs lab, 2-turn ownership & context comparison runner, offline graph wiring auditor, unit tests, clean teardown script, and Exam Section `3.3` decision card for **Lesson 6.4: Handoffs: transfer, agent tools and collaborative modes** in the *Google Cloud Certified Professional Agentic Architect* course.

All ADK `2.15.1` APIs (`sub_agents`, `transfer_to_agent`, `AutoFlow` / `SingleFlow`, `disallow_transfer_to_parent`, `disallow_transfer_to_peers`, `BaseAgent.clone()`, `AgentTool`, `skip_summarization`, `propagate_grounding_metadata`, `include_plugins`, and ADK 2.x collaborative sub-agent `mode="chat" | "task" | "single_turn"` with `finish_task`) were verified against official public documentation and installed `google-adk==2.15.1` on **November 26, 2026**.

## Files in this kit

- [`kestrel_handoffs_lab/kestrel_handoffs/common.py`](kestrel_handoffs_lab/kestrel_handoffs/common.py) — Shared Kestrel Couriers domain tools (`lookup_parcel`, `adjudicate_delay_claim`, `lookup_hub_hours`), two-turn `KC-88412` refund + Denver hub hours scenario prompts, and model defaults (`gemini-3.8-flash` coordinator, `gemini-3.5-flash-lite` specialist).
- [`kestrel_handoffs_lab/kestrel_handoffs/pattern_transfer.py`](kestrel_handoffs_lab/kestrel_handoffs/pattern_transfer.py) — Pattern 1: LLM-driven Transfer (`sub_agents=[claims_specialist]`, default `mode="chat"`, `disallow_transfer_to_parent`, `disallow_transfer_to_peers`, and `demonstrate_single_parent_clone()` proving the single-parent `ValidationError` and `.clone()` fix).
- [`kestrel_handoffs_lab/kestrel_handoffs/pattern_agent_tool.py`](kestrel_handoffs_lab/kestrel_handoffs/pattern_agent_tool.py) — Pattern 2: Agent-as-a-Tool (`AgentTool(agent=claims_specialist, skip_summarization=False|True, include_plugins=True, propagate_grounding_metadata=False)` keeping `parent_agent=None` and isolated nested sessions).
- [`kestrel_handoffs_lab/kestrel_handoffs/pattern_collaborative.py`](kestrel_handoffs_lab/kestrel_handoffs/pattern_collaborative.py) — Pattern 3: ADK 2.x Collaborative Sub-Agent Modes (`mode="task"` auto-injecting `_TaskAgentTool` + `finish_task` automatic return on an isolated sub-branch, and `mode="single_turn"` inline parallel delegation via `_SingleTurnAgentTool`).
- [`kestrel_handoffs_lab/compare_handoffs.py`](kestrel_handoffs_lab/compare_handoffs.py) — Runs the same 2-turn `KC-88412` conversation across every pattern (`--inspect-wiring`, `--pattern transfer`, `--disallow-return`, `--pattern agent-tool`, `--skip-summarization`, `--pattern collaborative --collab-mode task|single_turn`, `--pattern all`, and optional `--live` against Gemini).
- [`kestrel_handoffs_lab/test_handoffs_lab.py`](kestrel_handoffs_lab/test_handoffs_lab.py) — 9 unit and ADK `2.15.1` integration tests verifying graph flows, single-parent `.clone()`, Turn 2 ownership, isolated branches, and CLI output contracts.
- [`kestrel_handoffs_lab/handoffs-decision-card.md`](kestrel_handoffs_lab/handoffs-decision-card.md) — Concise Exam Section `3.3` reference card covering the 3-way delegation matrix, selection heuristics, and four named exam traps.
- [`kestrel_handoffs_lab/cleanup.sh`](kestrel_handoffs_lab/cleanup.sh) — Safe local cleanup script (`--dry-run` preview or apply) confirming `0` cloud resources and `$0.00/hr` idle cost.
- [`kestrel_handoffs_lab/.env.example`](kestrel_handoffs_lab/.env.example) — Environment template for optional `--live` Gemini runs (`GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, model IDs).

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_handoffs_lab

# 1. Audit all five ADK 2.15.1 graph wirings offline (flows, auto-tools, .clone() rule)
uv run --with google-adk==2.15.1 python3 compare_handoffs.py --inspect-wiring

# 2. Run Pattern 1: Transfer (default chat mode + disallow-return fallback)
uv run --with google-adk==2.15.1 python3 compare_handoffs.py --pattern transfer
uv run --with google-adk==2.15.1 python3 compare_handoffs.py --pattern transfer --disallow-return

# 3. Run Pattern 2: AgentTool (default synthesis + skip_summarization=True)
uv run --with google-adk==2.15.1 python3 compare_handoffs.py --pattern agent-tool
uv run --with google-adk==2.15.1 python3 compare_handoffs.py --pattern agent-tool --skip-summarization

# 4. Run Pattern 3: ADK 2.x Collaborative Modes (task + single_turn)
uv run --with google-adk==2.15.1 python3 compare_handoffs.py --pattern collaborative --collab-mode task
uv run --with google-adk==2.15.1 python3 compare_handoffs.py --pattern collaborative --collab-mode single_turn

# 5. Compare all four modes side by side on one table
uv run --with google-adk==2.15.1 python3 compare_handoffs.py --pattern all

# 6. Run all 9 unit & ADK 2.15.1 graph tests
uv run --with google-adk==2.15.1 python3 test_handoffs_lab.py -q

# 7. Clean up local cache files (preview first, then apply)
./cleanup.sh --dry-run
./cleanup.sh
```

To execute live LLM calls against Gemini `3.8 Flash` and `3.5 Flash-Lite`, copy `.env.example` to `.env`, configure your Google Cloud project or API credentials, and append `--live` to `compare_handoffs.py`.

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (local `google-adk==2.15.1` `Runner` execution; zero Google Cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh --dry-run` to inspect local cache files and `./cleanup.sh` to remove `__pycache__` / `.adk` artifacts.

## Official documentation (verified 2026-11-26)

- **ADK Workflows Overview:** https://adk.dev/workflows/
- **ADK Multi-Agent Patterns (Coordinator & Dispatcher):** https://adk.dev/workflows/patterns/#coordinator-and-dispatcher
- **ADK Agent-as-a-Tool (`AgentTool`):** https://adk.dev/tools-custom/function-tools/#agent-tool
- **ADK Collaborative Agent Teams (`chat`, `task`, `single_turn`):** https://adk.dev/workflows/collaboration/
- **ADK Built-in Tool Limitations & Isolation:** https://adk.dev/tools/limitations/
- **ADK LLM Agents Reference:** https://adk.dev/agents/llm-agents/
