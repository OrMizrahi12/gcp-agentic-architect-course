# Lesson 4.6 — State, Callbacks and Plugins

This folder contains the standalone `google-adk 2.15.1` Kestrel Couriers `Dispatch` agent package, deterministic per-agent callbacks, App-wide `BasePlugin` governance implementation, live scenario runner (`Scenarios 1–3`), stdlib unit test suite, Exam Section `3.1` cheat sheet, environment template, and zero-cost local cleanup script for **Lesson 4.6: State, callbacks and plugins** in the *Google Cloud Certified Professional Agentic Architect* course.

All `google-adk 2.15.1` APIs, Python 3.11+ requirements, four state scopes (`(none)`, `user:`, `app:`, `temp:`), `EventActions.state_delta` persistence rules, optional `{key?}` instruction templating, exact Python keyword callback parameter names, `BasePlugin` precedence, and `App(plugins=[...])` registration were verified against official ADK documentation and `google/adk-python v2.15.1` on **November 26, 2026**.

## Files in this kit

- [`kestrel_state_plugins/kestrel_dispatch/__init__.py`](kestrel_state_plugins/kestrel_dispatch/__init__.py) — Standard ADK package export (`from . import agent as agent`).
- [`kestrel_state_plugins/kestrel_dispatch/state_and_tools.py`](kestrel_state_plugins/kestrel_dispatch/state_and_tools.py) — Implements `lookup_and_store_state` (writing session, `user:`, `app:`, and `temp:` keys via `ToolContext.state`), `issue_refund`, `snapshot_state_scopes`, and the in-process `REFUND_LEDGER`.
- [`kestrel_state_plugins/kestrel_dispatch/callbacks.py`](kestrel_state_plugins/kestrel_dispatch/callbacks.py) — Implements `guard_card_before_model`, `enforce_refund_cap_before_tool` (deterministic `$50.00` auto-refund cap returning `blocked_by_callback` or `None`), and `after_tool_audit_stamp` using ADK Python's exact keyword parameter names.
- [`kestrel_state_plugins/kestrel_dispatch/audit_plugin.py`](kestrel_state_plugins/kestrel_dispatch/audit_plugin.py) — Implements `KestrelGovernancePlugin(BasePlugin)` with `async def` keyword-only hooks (`on_user_message_callback`, `before_agent_callback`, `before_model_callback`, `before_tool_callback` with `tool_args`, and `on_tool_error_callback`).
- [`kestrel_state_plugins/kestrel_dispatch/agent.py`](kestrel_state_plugins/kestrel_dispatch/agent.py) — Defines `root_agent` (`kestrel_dispatch` on `gemini-3.8-flash` with optional `{key?}` templating, `output_key="last_dispatch_reply"`, and local callbacks), `billing_helper` (`gemini-3.5-flash-lite` with zero local callbacks), and `app = App(name="kestrel_dispatch", root_agent=root_agent, plugins=[governance_plugin])`.
- [`kestrel_state_plugins/run_demo.py`](kestrel_state_plugins/run_demo.py) — Runs live ADK Scenarios 1–3 (`--scenario 1|2|3|all`, `--json-out`) plus an offline `--dry-run` formatting preview.
- [`kestrel_state_plugins/test_state_callbacks_plugins.py`](kestrel_state_plugins/test_state_callbacks_plugins.py) — 6 zero-dependency stdlib unit tests verifying all four state scopes and `temp:` partitioning, optional `{key?}` templating and `output_key`, `$68` blocked vs `$35` allowed refund callback behavior, card PII short-circuiting, Plugin-before-Callback precedence, `on_tool_error_callback`, `App` wiring, and asset hygiene.
- [`kestrel_state_plugins/state-callbacks-plugins-card.md`](kestrel_state_plugins/state-callbacks-plugins-card.md) — Exam Section `3.1` field reference covering all four state scopes, safe vs broken state writes, six agent callbacks, `BasePlugin` vs Agent Callbacks, and four named exam traps.
- [`kestrel_state_plugins/.env.example`](kestrel_state_plugins/.env.example) — Safe environment template (`GOOGLE_GENAI_USE_ENTERPRISE=TRUE`, placeholder project ID, `GOOGLE_CLOUD_LOCATION=global`). Copy to `kestrel_dispatch/.env` for live runs; never commit `.env`.
- [`kestrel_state_plugins/cleanup.sh`](kestrel_state_plugins/cleanup.sh) — Safe local cleanup script (`--dry-run` supported) removing local `.adk/` storage, demo JSON outputs, and `__pycache__`, confirming `$0.00/hr` idle cost.

## Quick start (offline, `$0.00/hr`)

```bash
cd kestrel_state_plugins

# 1. Run all 6 stdlib unit tests (no API calls or cloud resources needed)
python3 -m unittest test_state_callbacks_plugins.py -v

# 2. Preview all three scenario outputs offline
python3 run_demo.py --dry-run

# 3. Preview local cleanup
./cleanup.sh --dry-run
```

## Live Google Cloud / ADK runs (Python 3.11+, `google-adk==2.15.1`)

Authenticate locally with Application Default Credentials (`gcloud auth application-default login`), enable `aiplatform.googleapis.com`, and copy `.env.example` to `kestrel_dispatch/.env` with your Google Cloud project ID.

```bash
cd kestrel_state_plugins

# Scenario 1: Four state scopes, output_key & temp: cleanup across sess_1 -> sess_2
python3 run_demo.py --scenario 1

# Scenario 2: Deterministic before_tool_callback ($68 blocked -> 0 rows; $35 allowed -> 1 row)
python3 run_demo.py --scenario 2

# Scenario 3: App-wide BasePlugin PII block (0 Gemini calls) & billing_helper cross-agent audit
python3 run_demo.py --scenario 3 --json-out demo-results.json
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (unit tests and `--dry-run` make zero API calls; live ADK runs incur standard pay-per-token Gemini usage only, with zero persistent cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh` (or `./cleanup.sh --dry-run` first) to stop any stray local `adk web` server and remove local ephemeral files.

## Official documentation (verified 2026-11-26)

- **State: The Session's Scratchpad:** https://adk.dev/sessions/state/
- **Session & SessionServices:** https://adk.dev/sessions/session/
- **Callbacks Overview:** https://adk.dev/callbacks/
- **Types of Callbacks:** https://adk.dev/callbacks/types-of-callbacks/
- **Callbacks Design Patterns & Best Practices:** https://adk.dev/callbacks/design-patterns-and-best-practices/
- **Plugins (`BasePlugin` & `App(plugins=...)`):** https://adk.dev/plugins/
- **Context (`CallbackContext`, `ToolContext`, `ReadonlyContext`):** https://adk.dev/context/
- **App Class (`google.adk.apps.App`):** https://adk.dev/apps/
- **`google-adk` on PyPI:** https://pypi.org/project/google-adk/
