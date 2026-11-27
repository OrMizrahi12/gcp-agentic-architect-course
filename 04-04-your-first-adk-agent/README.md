# Lesson 4.4 — Your First ADK Agent: Agent, Runner, Sessions and adk web

This folder contains the standalone `google-adk 2.15.1` Kestrel Couriers `Dispatch` agent package, programmatic `Runner` + `InMemorySessionService` event-stream inspector, stdlib unit test suite, Exam Section `3.1` anatomy & events study card, environment template, and zero-cost cleanup script for **Lesson 4.4: Your first ADK agent: Agent, Runner, Sessions and adk web** in the *Google Cloud Certified Professional Agentic Architect* course.

All `google-adk 2.15.1` APIs, Python 3.11+ requirements, `FunctionTool` schema rules, environment variables (`GOOGLE_GENAI_USE_ENTERPRISE=TRUE`), CLI flags, and ADK 2.0 workflow runtime behaviors were verified against official ADK and Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_adk_starter/kestrel_dispatch/__init__.py`](kestrel_adk_starter/kestrel_dispatch/__init__.py) — Standard ADK package export (`from . import agent as agent`) required by `AgentLoader`.
- [`kestrel_adk_starter/kestrel_dispatch/agent.py`](kestrel_adk_starter/kestrel_dispatch/agent.py) — Defines `root_agent = Agent(name="kestrel_dispatch", model="gemini-3.8-flash", ...)` with typed `lookup_parcel` and `check_delay_credit` tools returning structured status dictionaries (`KC-88412` `$45.00` auto-approved, `KC-77204` `$80.00` supervisor approval required, `KC-90318` on-time).
- [`kestrel_adk_starter/inspect_events.py`](kestrel_adk_starter/inspect_events.py) — Programmatic `Runner` + `InMemorySessionService` event-stream inspector (`--prompt`, `--json-out`, plus offline `--dry-run`) showing every `function_call`, `function_response`, and `final_response` `Event` alongside total session event count.
- [`kestrel_adk_starter/test_kestrel_tools.py`](kestrel_adk_starter/test_kestrel_tools.py) — 9 zero-dependency stdlib unit tests validating `root_agent` package exports, tool contracts, structured error dicts, `$50.00` supervisor approval cap, type annotations & Google-style docstrings, dry-run formatting, syntax, and hygiene.
- [`kestrel_adk_starter/.env.example`](kestrel_adk_starter/.env.example) — Safe environment variable template (`GOOGLE_GENAI_USE_ENTERPRISE=TRUE`, placeholder project ID, `GOOGLE_CLOUD_LOCATION=global`). Copy to `kestrel_dispatch/.env` for live runs; never commit `.env`.
- [`kestrel_adk_starter/adk-anatomy-and-events-card.md`](kestrel_adk_starter/adk-anatomy-and-events-card.md) — Exam Section `3.1` quick-reference card covering package layout, FunctionTool schema rules, `adk run` vs `adk web` vs `Runner`, `Event` anatomy, and four named exam traps.
- [`kestrel_adk_starter/cleanup.sh`](kestrel_adk_starter/cleanup.sh) — Safe local cleanup script (`--dry-run` supported) stopping stray local `adk web` processes, clearing local `.adk/` SQLite sessions, and confirming `$0.00/hr` idle cost.

## Quick start (offline, `$0.00/hr`)

```bash
cd kestrel_adk_starter

# 1. Run all 9 stdlib unit tests (no API calls or cloud resources needed)
python3 -m unittest test_kestrel_tools.py -v

# 2. Preview the 5-event Runner trace offline
python3 inspect_events.py --dry-run

# 3. Preview local cleanup
./cleanup.sh --dry-run
```

## Live Google Cloud / ADK runs (Python 3.11+, `google-adk==2.15.1`)

Authenticate locally with Application Default Credentials (`gcloud auth application-default login`), enable `aiplatform.googleapis.com`, and copy `.env.example` to `kestrel_dispatch/.env` with your Google Cloud project ID.

```bash
cd kestrel_adk_starter

# 1. Interactive terminal chat (default SQLite session in .adk/session.db)
adk run kestrel_dispatch

# 2. Programmatic Runner + InMemorySessionService event inspector
python3 inspect_events.py --json-out live-events.json

# 3. Local browser Dev UI (ALWAYS run from the parent kestrel_adk_starter/ folder; local dev only)
adk web --port 8000
# Open http://127.0.0.1:8000 and inspect Events, Traces, and State
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (unit tests and `--dry-run` make zero API calls; live ADK runs incur standard pay-per-token Gemini usage only, with zero persistent cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh` (or `./cleanup.sh --dry-run` first) to stop any local `adk web` server and remove ephemeral `.adk/` session files.

## Official documentation (verified 2026-11-26)

- **ADK Python Quickstart:** https://adk.dev/get-started/python/
- **Connect ADK to Google Cloud & Agent Platform:** https://adk.dev/get-started/google-cloud/
- **Simple Agents (`LlmAgent` / `Agent`):** https://adk.dev/agents/llm-agents/
- **Function Tools:** https://adk.dev/tools-custom/function-tools/
- **Events & `EventActions`:** https://adk.dev/events/
- **Runtime Event Loop:** https://adk.dev/runtime/event-loop/
- **Command Line (`adk run`):** https://adk.dev/runtime/command-line/
- **Web Interface (`adk web`):** https://adk.dev/runtime/web-interface/
- **Sessions & `InMemorySessionService`:** https://adk.dev/sessions/session/
- **ADK 2.0 Workflow Runtime:** https://adk.dev/2.0/
