# Lesson 4.5 — Tools: Functions, Toolsets and Agents as Tools

This folder contains the standalone `google-adk 2.15.1` Kestrel Couriers three-layer tools lab, local REST Tracking & SLA API, OpenAPI `3.0.3` specification, filtered `OpenAPIToolset` + `ToolContext` + `AgentTool` wiring, live catalog/trace inspector, Exam Section `3.1` reference card, 10 local unit tests, environment template, and zero-cost cleanup script for **Lesson 4.5: Tools: functions, toolsets and agents as tools** in the *Google Cloud Certified Professional Agentic Architect* course.

All `google-adk 2.15.1` APIs, `FunctionTool` schema rules, `ToolContext` injection & `temp:` state behavior, `OpenAPIToolset` (`tool_filter`, `allow_private_network_access`), `AgentTool` options (`skip_summarization`, `include_plugins`, `propagate_grounding_metadata`), and ADK single built-in tool limitations were verified against official ADK documentation and PyPI on **November 26, 2026**.

## Files in this kit

- [`kestrel_tools_lab/kestrel_dispatch/__init__.py`](kestrel_tools_lab/kestrel_dispatch/__init__.py) — Standard ADK package export (`from . import agent as agent`) required by `AgentLoader`.
- [`kestrel_tools_lab/kestrel_dispatch/agent.py`](kestrel_tools_lab/kestrel_dispatch/agent.py) — Combines all three ADK tool layers on `root_agent = Agent(name="kestrel_dispatch", model="gemini-3.8-flash", ...)`:
  - **Layer 1 (Custom Function Tools + `ToolContext`):** `record_customer_preference` and `check_refund_cap` (`ToolContext` auto-injected & hidden from Gemini's schema, `temp:last_tracking_id` intra-turn state handoff, `tracking_id: str = ""` explicit default, structured `{"status": "ok"|"error"}` dicts).
  - **Layer 2 (`OpenAPIToolset` + `tool_filter`):** Loads `kestrel_tracking_openapi.yaml`, allowlists only `["get_parcel_status", "get_hub_delay"]` to exclude destructive `delete_parcel_record` (`DELETE`), and sets `allow_private_network_access=True` strictly for the local `127.0.0.1:8091` lab server.
  - **Layer 3 (`AgentTool`):** Wraps a focused `policy_auditor` specialist on `gemini-3.5-flash-lite` with `skip_summarization=False` so `kestrel_dispatch` keeps control of the conversation and synthesizes the final customer reply.
- [`kestrel_tools_lab/mock_tracking_api.py`](kestrel_tools_lab/mock_tracking_api.py) — Zero-dependency stdlib `ThreadingHTTPServer` on `127.0.0.1:8091` serving `GET /health`, `GET /parcels/{tracking_id}`, `GET /hubs/{hub_code}/status`, and `DELETE /parcels/{tracking_id}` (admin route excluded by `tool_filter`).
- [`kestrel_tools_lab/kestrel_tracking_openapi.yaml`](kestrel_tools_lab/kestrel_tracking_openapi.yaml) — OpenAPI `3.0.3` spec defining `getParcelStatus`, `getHubDelay` (`enum: [CHI-04, EWR-02, DAL-01]`), and `deleteParcelRecord`.
- [`kestrel_tools_lab/inspect_tools_trace.py`](kestrel_tools_lab/inspect_tools_trace.py) — Schema catalog inspector (`--inspect-catalog`), programmatic live multi-tool `Runner` trace (`--live --json-out live-tools-trace.json`), and offline formatter check (`--dry-run`).
- [`kestrel_tools_lab/test_kestrel_tools_lab.py`](kestrel_tools_lab/test_kestrel_tools_lab.py) — 10 local unit tests validating live loopback HTTP `GET`/`DELETE`/`404`, OpenAPI YAML parsing, `tool_filter` exclusion of `delete_parcel_record`, `ToolContext` `temp:` handoff, structured error dicts, agent wiring, `<= 76`-column line widths, and `cleanup.sh` syntax.
- [`kestrel_tools_lab/tool-design-and-agent-tool-card.md`](kestrel_tools_lab/tool-design-and-agent-tool-card.md) — Exam Section `3.1` quick-reference card covering the 4-mechanism comparison matrix, tool design checklist, `AgentTool` options, and four named exam traps.
- [`kestrel_tools_lab/.env.example`](kestrel_tools_lab/.env.example) — Safe environment variable template (`GOOGLE_GENAI_USE_ENTERPRISE=TRUE`, placeholder project ID, `GOOGLE_CLOUD_LOCATION=global`). Copy to `.env` or `kestrel_dispatch/.env` for live runs; never commit `.env`.
- [`kestrel_tools_lab/cleanup.sh`](kestrel_tools_lab/cleanup.sh) — Safe local cleanup script (`--dry-run` supported) stopping local `mock_tracking_api.py` and `adk web` processes, clearing ephemeral `.adk/` and trace files, and confirming `$0.00/hr` idle cost.

## Quick start (offline, `$0.00/hr`)

```bash
cd kestrel_tools_lab

# 1. Run all 10 unit tests (requires PyYAML; uses built-in ADK stubs if google-adk is not installed)
python3 -m unittest test_kestrel_tools_lab.py -v

# 2. Verify event formatter offline
python3 inspect_tools_trace.py --dry-run

# 3. Preview local cleanup
./cleanup.sh --dry-run
```

## Live Google Cloud / ADK runs (Python 3.11+, `google-adk==2.15.1`)

Authenticate locally with Application Default Credentials (`gcloud auth application-default login`), enable `aiplatform.googleapis.com`, and copy `.env.example` to `kestrel_dispatch/.env` with your Google Cloud project ID.

```bash
cd kestrel_tools_lab

# 1. Start the local Kestrel Tracking & SLA REST API on 127.0.0.1:8091
python3 mock_tracking_api.py --quiet &
curl -s http://127.0.0.1:8091/health
curl -s http://127.0.0.1:8091/parcels/KC-77204

# 2. Inspect exact ADK schemas (proves delete_parcel_record filtered out & tool_context hidden)
python3 inspect_tools_trace.py --inspect-catalog

# 3. Run the live multi-tool trace across OpenAPIToolset, ToolContext, and AgentTool
python3 inspect_tools_trace.py --live --json-out live-tools-trace.json

# 4. Inspect State and nested policy_auditor Traces visually in ADK Web (local dev only)
adk web --port 8000
# Open http://127.0.0.1:8000, select kestrel_dispatch, and inspect Events, State, and Traces
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (unit tests, local mock API, `--inspect-catalog`, and `--dry-run` incur zero cloud cost; live ADK runs incur standard pay-per-token Gemini usage only, with zero persistent cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh` (or `./cleanup.sh --dry-run` first) to stop `mock_tracking_api.py` and `adk web` and remove ephemeral `.adk/` and trace files.

## Official documentation (verified 2026-11-26)

- **Custom Function Tools & `AgentTool`:** https://adk.dev/tools-custom/function-tools/
- **Custom Tools & `BaseToolset`:** https://adk.dev/tools-custom/
- **Integrate REST APIs with `OpenAPIToolset`:** https://adk.dev/tools-custom/openapi-tools/
- **Tool Authentication:** https://adk.dev/tools-custom/authentication/
- **Built-in Tool Limitations & Workarounds:** https://adk.dev/tools/limitations/
- **Parallel Tool Execution Performance:** https://adk.dev/tools-custom/performance/
- **ADK Context & `temp:` State:** https://adk.dev/context/
- **`google-adk` on PyPI:** https://pypi.org/project/google-adk/
