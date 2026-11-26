# Agent Data Decision Card — Lesson 4.9 (Exam Sections 3.1 & 3.2)

Verified live against official Google Cloud & ADK documentation: 2026-11-26.
Running project: Kestrel Couriers (`Dispatch` support desk).

## 1. Five Core Google Cloud Data Services + Managed Sessions & Memory Bank

| Service | Data Shape & Latency | Best Agentic Role | ADK / Platform Hook |
|---|---|---|---|
| Firestore (Native / Ent) | NoSQL JSON, 1-9 ms, 99.999% MR | Ticket metadata, live UI sync, 2048d KNN | `find_nearest`, TTL (~24h), Java-only `FirestoreSessionService` |
| Cloud SQL (PG/MySQL/SQLS) | Relational ACID, 1-10 ms, HA VM | Orders, refund ledger, VPC sessions + `pgvector` | `DatabaseSessionService` (`asyncpg`), `sqladmin` MCP, MCP Toolbox |
| Memorystore (Valkey/Redis) | In-memory KV, <1 ms, volatile | Rate limits, tool/prompt cache, short locks | Atomic TTL keys, `adk-redis` (community), `memorystore`/`redis` MCP |
| BigQuery | Serverless OLAP, ~secs, PB SQL | LLM/tool telemetry, evals, token cost, BI | `BigQueryAgentAnalyticsPlugin` (`v_llm_response`), `BigQueryToolset` |
| Cloud Storage (GCS) | Unstructured blobs, 11-9s dur | Damage photos, PDFs, RAG buckets, archives | `GcsArtifactService` (`gs://`), Lifecycle, Bucket/Object Lock |
| Managed Sessions & MB | Thread state + cross-session | Short-term turns (365d TTL) + user facts | `VertexAiSessionService`, `VertexAiMemoryBankService` (any runtime) |

## 2. Hard Limits & Scale-Up Boundaries

- **Firestore:** Native mode max document size = `1 MiB` (`1,048,576` bytes);
  Enterprise edition with MongoDB compatibility raises document limit to
  `16 MiB` and adds 180+ query stages. Vector search (`find_nearest`) is KNN
  up to `2,048` dimensions (`EUCLIDEAN`, `COSINE`, `DOT_PRODUCT`). TTL
  deletes stale documents asynchronously (typically within 24 hours).
- **Cloud SQL vs AlloyDB vs Spanner:**
  - Start on **Cloud SQL for PostgreSQL** for regional OLTP, foreign keys,
    `SELECT ... FOR UPDATE` row locks, `pgvector` (v0.8.5), and Python ADK
    `DatabaseSessionService` (`postgresql+asyncpg://`).
  - Step up to **AlloyDB for PostgreSQL** when you need PostgreSQL HTAP
    columnar analytics or high-throughput ScaNN vector search (`AlloyDB AI`).
  - Step up to **Spanner** when you need global multi-region horizontal
    writes with external consistency (`TrueTime`) and `99.999%` availability.
- **Memorystore:** Valkey (7.2-9.1, Cluster Mode Enabled/Disabled) and Redis
  Cluster provide sub-millisecond reads/writes and 0-5 cross-zone replicas
  per shard, but RAM is volatile/evictable (even with RDB/AOF snapshots).
  NEVER make Memorystore the sole durable financial or audit store.
- **BigQuery:** Decoupled compute and columnar storage built for petabyte
  OLAP (`terabytes in seconds`). ADK's `BigQueryAgentAnalyticsPlugin`
  (`google-adk[bigquery-analytics]>=2.7.0`, CLI `--bq-analytics`) streams
  28 event types asynchronously over the **BigQuery Storage Write API**
  (never blocking or failing a turn) and creates 25 views including
  `v_llm_response` (prompt, completion, cached, and thinking tokens). Use
  `BigQueryToolset` with `WriteMode.BLOCKED` for safe read-only BI tools.
- **Cloud Storage:** Immutable objects with `99.999999999%` annual
  durability, storage classes (`Standard`, `Nearline` 30d, `Coldline` 90d,
  `Archive` 365d, plus `Autoclass`), **Object Lifecycle Management**,
  irreversible **Bucket Lock** (WORM compliance), and per-object
  **Object Retention Lock** (`Unlocked`/`Locked`, blocking KMS deletion).
  ADK `GcsArtifactService` auto-versions files (`user:` spans sessions).

## 3. Runtime-to-Storage Decision Bridge

- **Agent Runtime:** Defaults cleanly to Agent Platform Sessions + Memory
  Bank (zero schema ops, auto-wired via `GOOGLE_CLOUD_AGENT_ENGINE_ID`),
  plus `GcsArtifactService` (GCS), `BigQueryAgentAnalyticsPlugin`, and
  Cloud SQL / Firestore / Memorystore called via governed tools or MCP.
- **Cloud Run:** Stateless scale-to-zero containers. Omitting both
  `--session_service_uri` and `GOOGLE_CLOUD_AGENT_ENGINE_ID` falls back to
  `InMemorySessionService`, losing conversations on container recycle! Pass
  `agentengine://<id>` for least ops, `postgresql+asyncpg://` for existing
  Cloud SQL in VPC, or connect Firestore/Memorystore for live UI/caching.
- **GKE:** Ephemeral pods with full VPC/cluster control. Prefer the same
  external managed stores (Managed Sessions/Memory Bank, Cloud SQL,
  Firestore, Memorystore); use StatefulSets/PVs only for K8s-native needs.

## 4. Five Named Section 3.1 / 3.2 Exam Traps

1. **BigQuery as a live session or OLTP database:** Seconds-level analytical
   latency and poor single-row update throughput make BigQuery wrong for
   live turn state. Use Sessions/Cloud SQL/Firestore for OLTP; BigQuery for
   telemetry, evals, and BI.
2. **Memorystore as the sole durable system of record:** In-memory eviction
   and volatility disqualify Valkey/Redis from being the sole store for
   orders, refunds, or compliance logs.
3. **Stuffing binary blobs into session state or Firestore documents:**
   Firestore Native hard-caps documents at `1 MiB`, and inline blobs bloat
   every turn's context window. Offload files to GCS (`GcsArtifactService`).
4. **Cloud Run / GKE without `--session_service_uri` (and Java Firestore):**
   Unconfigured Cloud Run/GKE falls back to `InMemorySessionService`. Also,
   ADK's native `FirestoreSessionService` is Java-only; Python uses
   `VertexAiSessionService` or `DatabaseSessionService` (`asyncpg`).
5. **Forcing global writes or high-QPS HTAP onto single-region Cloud SQL:**
   Know the exact boundary: **AlloyDB** for PostgreSQL HTAP & ScaNN vectors;
   **Spanner** for global multi-region ACID writes & `99.999%` SLA.
