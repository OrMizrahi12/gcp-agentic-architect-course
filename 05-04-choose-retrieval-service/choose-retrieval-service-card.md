# Choose a Retrieval Service — Exam Decision Card (L5.4)

Exam sections: **Section 3.2** (Enterprise knowledge, RAG & vector retrieval)
and **Section 1.2** (Securely connect and query enterprise data).
Facts re-checked live against official Google Cloud docs on `2026-11-26`.

---

## 1. Six-Service Decision Matrix

```text
SERVICE                OPS MODEL        CHOOSE WHEN
----------------------------------------------------------------------------
Agent Search           Turnkey SaaS     SaaS connectors (SharePoint, Jira,
(Vertex AI Search)                      Confluence, Salesforce, Drive, GCS)
                                        + per-user source ACLs + low ops.
RAG Engine             Managed RAG      Custom ADK/Python code needing
(ADK Knowledge Eng.)                    managed file ingestion, Layout/LLM
                                        parser, tuned chunks & 6 vector DBs.
Agent Retrieval        Managed Objects  Unified JSON + vectors, auto-embed,
(formerly VS 2.0)                       native Hybrid + RRF + VertexRanker,
                                        usage-billed KNN -> opt ANN, 0 VMs.
Vector Search (1.0)    ANN VMs (ScaNN)  Billion-vector scale, <10ms latency,
(MatchingEngineIndex)                   custom BYOE vectors, PSC/VPC access,
                                        existing external payload database.
Relational Vectors     SQL + Vectors    Single-SQL ACID joins & live filters
(Cloud SQL / AlloyDB                    (tenant_id, status, stock > 0) with
 / Spanner)                             ZERO sync lag to operational rows.
Memory Bank            Managed Memory   Evolving per-user facts/preferences
(VertexAiMemoryBank)                    across sessions (NEVER static docs).
```

### Relational Scale-Up & NoSQL Note
- **Cloud SQL (`pgvector` v0.8.5 + `google_ml_integration`):** Default when
  live business rows already sit in PostgreSQL at modest-to-medium scale.
- **AlloyDB for PostgreSQL (ScaNN index):** Step up for high-QPS PostgreSQL
  vector throughput, smaller memory footprint, and faster index builds.
- **Spanner (`KNN` / Enterprise & Enterprise Plus `ANN`):** Step up for
  global multi-region active writes with TrueTime external consistency and
  `99.999%` availability (`APPROX_COSINE_DISTANCE`, `APPROX_DOT_PRODUCT`).
- **Firestore (`find_nearest`):** Serverless NoSQL KNN up to `2,048` dims
  when live metadata already lives in Firestore (`1 MiB` Native / `16 MiB`
  Enterprise doc cap).

---

## 2. Five-Question Retrieval Elimination Tree (Stop at First YES)

```text
Q1. Evolving per-user facts across conversations (NOT a document corpus)?
    +-- YES -> Memory Bank (VertexAiMemoryBankService)
    +-- NO  -> Q2
Q2. Must filter/join vectors atomically with live ACID SQL rows (0 lag)?
    +-- YES -> Relational DB Vectors (Cloud SQL / AlloyDB / Spanner)
    +-- NO  -> Q3
Q3. Need turnkey SaaS connectors + per-user source ACLs + least ops?
    +-- YES -> Agent Search (Vertex AI Search / Discovery Engine)
    +-- NO  -> Q4
Q4. Want a managed file-to-chunk RAG pipeline (parsers + 6 vector DBs)?
    +-- YES -> RAG Engine (Serverless fast start; Spanner Basic/Scaled CMEK)
    +-- NO  -> Q5
Q5. Want unified payload + auto-embed + native Hybrid/RRF/Ranker, 0 VMs?
    +-- YES -> Agent Retrieval (formerly Vector Search 2.0)
    +-- NO  -> Vector Search (1.0) [billion-scale BYOE ScaNN + external DB]
```

---

## 3. Product Renames & Limits Cheat Block (`2026-11-26`)

```text
- Vertex AI Search           -> Agent Search (API: discoveryengine; ACLs
                                via Google Identity / WIF; Layout Parser GA)
- Vertex AI Vector Search 2  -> Agent Retrieval (REST vectorsearch/v1;
                                Payload DB ~$0.30/GiB-mo; 80k free Rank/30d)
- Vertex AI Vector Search 1  -> Vector Search (always-on VMs ~$68+/mo/node;
                                bare IDs only; minReplicaCount >= 2 for SLA)
- RAG Engine (ADK: Knowledge -> Serverless (us-central1 Preview, NO CMEK,
  Engine)                       100k KNN chunks, no sparse field) vs Spanner
                                (Basic 100 PUs ~$0.123/hr, CMEK supported)
- Memory Bank                -> Exact immutable scope (<=5 keys, no '*');
                                default no TTL; Preload vs LoadMemoryTool
```

---

## 4. Five Named Section 3.2 & 1.2 Exam Traps

```text
TRAP 1: Memory Bank as a 5,000-page SOP catalog.
  Memory Bank extracts evolving per-user facts; use Agent Search / RAG.

TRAP 2: Vector Search 1.0 when zero-VM ops or SaaS ACLs are required.
  VS 1.0 bills always-on VMs and returns bare IDs without source ACLs.

TRAP 3: Separate vector DB when results need live ACID stock/tenant filters.
  External indexes lag behind SQL writes; keep vectors in the relational DB.

TRAP 4: Confusing Agent Retrieval (VS 2.0) with Vector Search 1.0 or Search.
  Agent Retrieval = JSON+vectors+Hybrid+RRF; Agent Search = SaaS+ACLs.

TRAP 5: Picking RAG Engine Serverless for CMEK or native Hybrid search.
  Use RAG Spanner mode for CMEK; use Agent Retrieval for native Hybrid+RRF.
```
