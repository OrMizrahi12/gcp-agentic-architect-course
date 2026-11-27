# ADK Session Services Comparison Card (Exam Section 3.1)

Verified live 2026-11-26 against `google-adk 2.15.1` and Gemini Enterprise
Agent Platform Sessions (formerly Vertex AI Agent Engine Sessions).

## 1. Three Session Backends Side by Side

| Dimension | InMemory | Database (SQL) | VertexAi (Managed) |
|---|---|---|---|
| Storage | Process RAM | SQLAlchemy async DB | Managed Agent Platform |
| Durability | None (lost) | Survives restarts | Fully managed, durable |
| Multi-Replica | Broken | Shared (row locks) | Shared regional/global |
| Ops Overhead | Zero (local) | High (HA/VPC/pool) | Minimal (zero DB ops) |
| Memory Bank | Separate | Separate infra | Native same engine ID |
| Security | RAM only | VPC, Auth Proxy | IAM Cond, VPC-SC, CMEK |
| Cost | $0 | Always-on SQL node | $0.30/GiB-mo + API ops |
| Best Fit | Local tests | Cloud SQL / VPC | Least ops on GCP |

Note: ADK 2.15.1 also ships `SqliteSessionService(db_path)` (aiosqlite) for
local `adk run` / `adk web` `.adk/session.db` and `sqlite://` CLI URIs.

## 2. Constructors & CLI `--session_service_uri` (ADK 2.15.1)

```python
InMemorySessionService()
DatabaseSessionService(db_url="postgresql+asyncpg://user:pw@host/db")
SqliteSessionService(db_path="kestrel_sessions.db")
VertexAiSessionService(project=PID, location="us-central1",
                       agent_engine_id=EID)
```

```bash
adk api_server --session_service_uri=memory://
adk api_server --session_service_uri=sqlite:///./kestrel_sessions.db
adk api_server --session_service_uri=postgresql+asyncpg://...
adk api_server --session_service_uri=agentengine://${AGENT_ENGINE_ID}
```

Managed pricing (from Sep 1, 2026): `$0.30/GiB-month` Agent Storage +
`$0.085` (1 Agent Compute vCPU-h) per 3M reads and per 1M writes.
Quotas: 100 session writes/min, 300 event appends/min per region.
TTL: default 365 days (`ttl="86400s"` or `expire_time`, never both).

## 3. State Prefix Durability Matrix

| Prefix | Scope | InMemory | Database (SQL) | VertexAi |
|---|---|---|---|---|
| (none) | This session | RAM only | `sessions` | `session_state` |
| `user:` | User/all chat | RAM only | `user_states` | In session* |
| `app:` | App/all users | RAM only | `app_states` | In session* |
| `temp:` | 1 invocation | Stripped | Stripped | Stripped |

*`VertexAiSessionService.get_user_state()` always raises
`NotImplementedError`; use Memory Bank (L4.8) for cross-session recall.

## 4. Four Named Section 3.1 Exam Traps

- **TRAP 1 — Cloud Run autoscaling & session affinity myth:**
  `InMemorySessionService` passes single-instance local tests then fails
  with `SessionNotFoundError` across Cloud Run replicas. Setting
  `auto_create_session=True` silently starts empty sessions, and Cloud Run
  session affinity still breaks on restarts, rollouts, and scale-outs.
  In ADK 2.15.1, Cloud Run/GKE falls back to InMemory if no URI or
  `GOOGLE_CLOUD_AGENT_ENGINE_ID` is set.
- **TRAP 2 — Sync SQL drivers & local SQLite on Cloud Run:**
  `DatabaseSessionService` requires an async driver (`sqlite+aiosqlite`,
  `postgresql+asyncpg`, `mysql+aiomysql`). Local SQLite files inside a
  container remain ephemeral per-replica disk and cannot share state.
- **TRAP 3 — Managed Sessions provisioning & CLI `.env` quirk:**
  An empty Agent Runtime instance (`runtimes.create`) hosts Sessions with
  zero agent code deployed. Custom `session_id` IS supported (since Apr
  2026, `[a-z0-9-]` <=63 chars or <=9 digits). `adk web` ignores `.env`
  when `--session_service_uri` is passed — export project/location first.
- **TRAP 4 — `temp:` persistence & CMEK on `global` endpoint:**
  `temp:` keys are ALWAYS stripped before persistence on every backend.
  CMEK is NOT supported on `location="global"` (requires regional or
  multi-regional parent instance; single-region if deploying agent code).
