# Exam Reference Card: Vector Search (1.0) vs Agent Retrieval (formerly Vector Search 2.0)

Exam Guide Section: **3.2 — Enterprise knowledge, permissions and tools** · Verified against official Google Cloud docs on **2026-11-26** (docs last updated `2026-11-20 UTC`).

---

## 1. Official Naming & SDK Translation

| Former Name (Older Material) | Current Official Name (GEAP) | Primary SDK / API / Endpoint |
|---|---|---|
| Vertex AI Vector Search (1.0) | **Vector Search** on Gemini Enterprise Agent Platform | `google-cloud-aiplatform` (`MatchingEngineIndex`, `MatchingEngineIndexEndpoint`) · `aiplatform.googleapis.com/v1` |
| Vertex AI Vector Search 2.0 | **Agent Retrieval** on Gemini Enterprise Agent Platform | `google-cloud-vectorsearch` (`vectorsearch_v1`) · `vectorsearch.googleapis.com/v1` · `gcloud vector-search collections ...` |
| Vertex AI Search | **Agent Search** (out-of-the-box search & grounding, NOT Agent Retrieval) | `discoveryengine.googleapis.com` |
| Agent Retrieval Remote MCP (Preview) | **Agent Retrieval MCP server** (9 read-only tools; requires `roles/mcp.toolUser` + `roles/vectorsearch.viewer`) | `https://vectorsearch.googleapis.com/mcp` (Streamable HTTP, MCP `2026-07-28`) |

---

## 2. What YOU Manage vs What GOOGLE Manages

| Dimension | Vector Search (1.0) — ANN Index-as-a-Service | Agent Retrieval (formerly Vector Search 2.0) — Unified Engine |
|---|---|---|
| **Primary Resources** | `MatchingEngineIndex` (`TREE_AH` ScaNN or `BRUTE_FORCE`), `MatchingEngineIndexEndpoint`, `DeployedIndex` | `Collection` (JSON Schema draft-07, `additionalProperties` always `false`) + `DataObjects` + optional `Collection Index` (ANN) |
| **Embeddings** | **YOU manage** (BYOE): generate dense embeddings AND optional sparse TF-IDF/BM25/SPLADE vectors externally | **GOOGLE manages** auto-embeddings (`vertex_embedding_config` with `text-embedding-005`, `gemini-embedding-001`, or multimodal `gemini-embedding-2`) **OR** BYOE |
| **Raw Document Text / Payload** | **YOU manage separately**: `find_neighbors` returns `id`, `distance`, `sparse_distance` ONLY — hydrate raw text from Firestore, Cloud SQL, or Feature Store | **GOOGLE manages natively**: structured JSON payload + metadata + dense/sparse vectors live together in one `DataObject` |
| **Keyword / Hybrid Search** | **YOU manage sparse vectors**: train TF-IDF/BM25/SPLADE vectorizer, upload `sparse_embedding`, query via `HybridQuery(..., rrf_ranking_alpha=0.5)` | **GOOGLE manages natively**: built-in `TextSearch` (no sparse vectors needed!) + `SemanticSearch` + `VectorSearch` combined in one `BatchSearchDataObjects` RPC |
| **Rank Fusion (RRF)** | Single `rrf_ranking_alpha` (`1.0` = dense only, `0.0` = sparse only, `0.5` = equal weight) inside `HybridQuery` | Native `Ranker(rrf=ReciprocalRankFusion(weights=[...]))` across any combination of searches in `BatchSearchDataObjects` |
| **Cross-Encoder Reranking** | **YOU wire externally**: hydrate text by ID, then send a second RPC to the Discovery Engine Ranking API | **GOOGLE runs server-side**: `VertexRanker` (`semantic-ranker-fast@latest`, `top_n` 1–1000) inside `BatchSearchDataObjects` after RRF (80,000 free ranking units / 30 days) |
| **Serving Infrastructure** | **YOU provision VMs**: choose shard size (`SMALL` 2 GiB / `MEDIUM` 20 GiB / `LARGE` 50 GiB), machine type (`e2-standard-2` .. `n2d-standard-32`), replicas (`minReplicaCount >= 2` for SLA); initial deploy takes **20–30 min** | **Serverless KNN by default** (zero serving VMs, usage-based) + optional **Collection Index** (ANN `PERFORMANCE_OPTIMIZED` or `STORAGE_OPTIMIZED`, auto-tuned, optional dedicated replicas) |
| **Pricing & Idle Cost** | Always-on VM node-hours 24/7 (`e2-standard-2` ~$0.094/hr ≈ **$68/mo** per node even at 0 QPS) + **$3.00/GiB** index build/compaction + **$0.45/GiB** streaming ingest (or Storage-Optimized **$2.30/CU-hr**) | **Payload DB (KNN):** $0.000411/GiB-hr (~$0.30/GiB-mo), **$0.06/100k reads**, **$0.18/100k writes** (near **$0.00/hr** idle!). Optional ANN Index: **$0.065/CU-hr** (Performance, 2 GB RAM) or **$2.30/CU-hr** (Storage, 1 TB SSD) + **$0.45/GiB** writes |
| **Security & Governance** | VPC Peering, Private Service Connect (PSC), VPC-SC, CMEK (Index + Endpoint must share the same KMS key) | VPC-SC, CMEK on Collections (`encryption_spec`, immutable after creation, same-region KMS key + P4 SA `gcp-sa-vectorsearch`), strict Draft-07 validation |
| **Migration Path** | Source JSONL (`id`, `embedding`, `sparse_embedding`, `restricts`, `numeric_restricts`) in Cloud Storage | `ImportDataObjects` API with automatic Vector Search 1.0 JSON detection (`detect_and_convert_vs1_json`) |
| **When to Pick** | Existing billion-scale custom ScaNN BYOE pipelines, strict private PSC/VPC-peered endpoints, custom per-shard machine tuning, or `BATCH_UPDATE` / `STREAM_UPDATE` legacy integrations | New agentic retrieval workloads needing unified JSON + vectors, auto-embeddings, zero-VM start, built-in `TextSearch` + RRF + server-side `VertexRanker`, or remote MCP access |

---

## 3. Hybrid Search + RRF + Reranking Formula

1. **Why Dense-Only Fails:** Embedding models treat arbitrary parcel IDs (`KC-88412`), SKUs, and error codes (`ERR-409-COLDCHAIN`) as out-of-domain tokens, so generic semantic prose outranks the exact runbook.
2. **Why Keyword-Only Fails:** Lexical matching misses paraphrases (`"frozen vaccine box arrived warm"` vs `"sub-zero immunobiological thermal excursion"`) and gets tricked by homonyms (`"frozen billing account"` + `"cardboard box"`).
3. **Reciprocal Rank Fusion (RRF):** Combines incompatible scales (cosine `0..1` and text BM25 `0..25`) using rank position alone:
   $$\text{RRF}(d) = \sum_{i} \frac{w_i}{k + \text{rank}_i(d)}$$
4. **VertexRanker (Cross-Encoder Rerank):** Scores the top-N RRF candidates (`top_n` up to `1000`, `combine.top_k <= top_n`) directly against the natural-language query server-side, promoting exact intent matches to Rank #1.

---

## 4. Four Named Section 3.2 Exam Traps

1. **Trap 1 — Expecting Vector Search 1.0 to return raw document text.**
   Vector Search 1.0 is an ANN index-as-a-service: `find_neighbors` returns only datapoint IDs, distances, and restricts. If an exam scenario demands a single unified store for JSON payloads and vectors with no auxiliary database, pick **Agent Retrieval** (formerly Vector Search 2.0), NOT Vector Search 1.0.
2. **Trap 2 — Deleting a Vector Search 1.0 `IndexEndpoint` before undeploying (and ignoring 24/7 VM billing).**
   An active `DeployedIndex` bills hourly VM node-hours 24/7 even at zero traffic, and deleting the `IndexEndpoint` fails until you call `undeploy_index` first, then delete the endpoint, then delete the index. Also note: fewer than 2 replicas per shard (`minReplicaCount < 2`) is excluded from the SLA!
3. **Trap 3 — Using dense-only semantic search on SKUs, parcel IDs, or error codes.**
   Whenever an exam prompt mentions exact part numbers, tariff codes (`HS-3002-15`), tracking numbers (`KC-88412`), or error codes alongside natural-language questions, the right design is **Hybrid Search** (semantic + text/sparse) merged with **Reciprocal Rank Fusion (RRF)** and optionally **VertexRanker**.
4. **Trap 4 — Enabling `VertexRanker` without the Discovery Engine API (or omitting RRF).**
   In Agent Retrieval `BatchSearchDataObjects`, **RRF is required** as the primary ranker before `VertexRanker`, AND the **Discovery Engine API (`discoveryengine.googleapis.com`) must be enabled** on the consumer project. Transient ranking outages fall back gracefully to RRF with a warning, whereas a disabled Discovery Engine API fails the **entire RPC** with `FAILED_PRECONDITION` and NO fallback!
