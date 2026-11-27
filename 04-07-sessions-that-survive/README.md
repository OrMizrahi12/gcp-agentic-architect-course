# Lesson 4.7 — Sessions That Survive: In-Memory, Database and Managed Sessions

This folder contains the standalone `google-adk 2.15.1` Kestrel Couriers two-replica session persistence lab, empty Agent Runtime session store provisioning script, Exam Section `3.1` backend comparison & trap card, 6 local unit tests, and safe `--dry-run` / `--apply` cloud cleanup script for **Lesson 4.7: Sessions that survive: in-memory, database and managed sessions** in the *Google Cloud Certified Professional Agentic Architect* course.

All `google-adk 2.15.1` session service implementations (`InMemorySessionService`, `SqliteSessionService`, `DatabaseSessionService`, `VertexAiSessionService`), state prefix durability rules (`temp:` stripping, `get_user_state()`), CLI `--session_service_uri` fallback rules, and Gemini Enterprise Agent Platform Sessions pricing, quotas, custom `session_id` rules, IAM Conditions, VPC Service Controls, and CMEK constraints were verified against official public documentation and PyPI on **November 26, 2026**.

## Files in this kit

- [`kestrel_sessions_lab/reproduce_context_loss.py`](kestrel_sessions_lab/reproduce_context_loss.py) — Two-replica Cloud Run simulator for Kestrel Couriers `Dispatch` (`gemini-3.8-flash`) testing `--backend memory | sqlite | managed`:
  - **Replica A (Turn 1):** Creates a session, calls `lookup_parcel_and_save_pref` writing all four `ToolContext` state scopes (`active_tracking_id`, `user:notify_channel`, `app:support_tier`, `temp:lookup_latency_ms`), and saves Turn 1.
  - **Replica B (Turn 2):** Instantiates a fresh independent `BaseSessionService` and `Runner(..., auto_create_session=False)`, checks `get_session`, inspects recovered events and state (verifying `temp:persisted=False`), probes `get_user_state()`, and either reproduces `SessionNotFoundError` (`--backend memory`) or recovers full context across replicas (`--backend sqlite` / `--backend managed`).
  - Also supports `--dry-run` strictly for offline unit-test verification.
- [`kestrel_sessions_lab/provision_managed_session_engine.sh`](kestrel_sessions_lab/provision_managed_session_engine.sh) — Idempotently creates or reuses an empty Agent Runtime parent instance (`POST .../v1beta1/projects/{project}/locations/{location}/reasoningEngines`) with zero agent code deployed (`$0.00/hr` idle compute) and writes `AGENT_ENGINE_ID` to `.session_engine.env` (`--dry-run` supported).
- [`kestrel_sessions_lab/session-services-comparison-card.md`](kestrel_sessions_lab/session-services-comparison-card.md) — Exam Section `3.1` quick-reference card covering all backends side by side, `google-adk 2.15.1` constructors and `--session_service_uri` CLI URIs, pricing and quotas, the State Prefix Durability Matrix, and four named Section `3.1` exam traps.
- [`kestrel_sessions_lab/test_sessions_lab.py`](kestrel_sessions_lab/test_sessions_lab.py) — 6 stdlib unit tests verifying Python compilation, `InMemorySessionService` cross-replica `SessionNotFoundError`, real local SQLite 4-table persistence (`sessions`, `events`, `user_states`, `app_states`) with `temp:` stripping and `get_user_state()`, managed backend dry-run formatting, `bash -n` and `--dry-run` checks on both shell scripts, and comparison card width and hygiene.
- [`kestrel_sessions_lab/cleanup.sh`](kestrel_sessions_lab/cleanup.sh) — Safe `--dry-run` (default) and `--apply` teardown script removing local SQLite database/trace files and deleting the provisioned Agent Runtime parent instance via `DELETE .../reasoningEngines/{id}?force=true` back to `$0.00/hr` idle cost.

## Quick start (offline, `$0.00/hr`)

```bash
cd kestrel_sessions_lab

# 1. Run all 6 stdlib unit tests (no cloud project or API calls required)
python3 -m unittest test_sessions_lab.py -v

# 2. Preview managed session store provisioning and cleanup without touching GCP
./provision_managed_session_engine.sh --dry-run
./cleanup.sh --dry-run
```

## Live Google Cloud / ADK runs (Python 3.11+, `google-adk[db,gcp]==2.15.1`)

Authenticate locally with Application Default Credentials (`gcloud auth application-default login`), enable `aiplatform.googleapis.com`, and export your Google Cloud project ID and region:

```bash
cd kestrel_sessions_lab
export GOOGLE_CLOUD_PROJECT="your-gcp-project-id"
export GOOGLE_CLOUD_LOCATION="global"
export GOOGLE_GENAI_USE_VERTEXAI="TRUE"
export SESSION_LOCATION="us-central1"

# 1. Reproduce cross-replica context loss under InMemorySessionService
python3 reproduce_context_loss.py --backend memory --json-out live-memory.json

# 2. Persist all 4 relational tables locally via DatabaseSessionService (sqlite+aiosqlite)
python3 reproduce_context_loss.py --backend sqlite --reset-db --json-out live-sqlite.json

# 3. Provision an empty Agent Runtime parent instance for Managed Sessions (zero code deployed)
./provision_managed_session_engine.sh
source .session_engine.env
echo "AGENT_ENGINE_ID=$AGENT_ENGINE_ID"

# 4. Run live multi-replica recovery on VertexAiSessionService (24h TTL)
python3 reproduce_context_loss.py --backend managed --json-out live-managed.json

# 5. Inspect supported --session_service_uri formats on adk api_server
adk api_server --help | grep -A 13 "session_service_uri"
```

> **CLI `.env` tip:** When running `adk web --session_service_uri=agentengine://${AGENT_ENGINE_ID}`, `adk web` ignores `.env` for the session URI, so export `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION` directly in your shell before launching.

## Cost & cleanup

- **Local tests & dry runs:** `$0.00/hr`.
- **Empty Agent Runtime parent instance:** `$0.00/hr` idle compute (no agent code deployed). Managed Sessions usage bills `$0.30/GiB-month` Agent Storage plus `$0.085` (1 Agent Compute vCPU-h) per 3M reads and per 1M writes (effective September 1, 2026); live Gemini turns incur standard pay-per-token usage.
- **Mandatory cleanup after live runs:** Preview with `./cleanup.sh --dry-run`, then run `./cleanup.sh --apply` to remove local SQLite/JSON files and delete the Agent Runtime engine (`DELETE .../reasoningEngines/{id}?force=true`), confirming `$0.00/hr` idle cost.

## Official documentation (verified 2026-11-26)

- **ADK Sessions (`BaseSessionService`, `DatabaseSessionService`, `VertexAiSessionService`):** https://adk.dev/sessions/session/
- **ADK State (`no prefix`, `user:`, `app:`, `temp:`):** https://adk.dev/sessions/state/
- **ADK CLI & API Server (`--session_service_uri`):** https://adk.dev/runtime/api-server/
- **ADK Cloud Run Deployment:** https://adk.dev/deploy/cloud-run/
- **Agent Platform Sessions Overview (VPC-SC, CMEK):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/sessions
- **Manage Sessions with ADK:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/sessions/manage-with-adk
- **Manage Sessions with Console / REST API:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/sessions/manage-with-api
- **IAM Conditions (`sessionUserId`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/sessions/iam-conditions
- **Agent Platform Quotas & Pricing:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/agent-quotas · https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
- **`google-adk` on PyPI:** https://pypi.org/project/google-adk/
