# Lesson 5.3 — Vector Search and Agent Retrieval (formerly Vector Search 2.0)

This folder contains the standalone Kestrel Couriers Dispatch runbook catalog, live Agent Retrieval (`google-cloud-vectorsearch` / `vectorsearch_v1`) benchmark script, classic Vector Search 1.0 (`MatchingEngineIndex` / `HybridQuery`) flow comparator, Exam Section `3.2` quick-reference card, pure-stdlib unit test suite, and safe teardown script for **Lesson 5.3: Vector Search 2.0 for agent retrieval** in the *Google Cloud Certified Professional Agentic Architect* course.

All official Google Cloud naming (`Agent Retrieval` formerly `Vector Search 2.0` vs classic `Vector Search` on Gemini Enterprise Agent Platform), SDK packages (`google-cloud-vectorsearch` `0.11.6`, `google-cloud-aiplatform` `2.10.0`), Collection Draft-07 schema rules (`additionalProperties: false`), auto-embedding models (`text-embedding-005`, `gemini-embedding-001`, multimodal `gemini-embedding-2`), Payload DB KNN pricing vs optional ANN Collection Index Capacity Units, `BatchSearchDataObjects` (`ReciprocalRankFusion` + server-side `VertexRanker` `semantic-ranker-fast@latest`, `80,000` free monthly ranking units), `ImportDataObjects` migration, Preview remote MCP server (`https://vectorsearch.googleapis.com/mcp`, 9 read-only tools), and CMEK/VPC-SC governance rules were verified live against official documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_catalog_docs.json`](kestrel_catalog_docs.json) — 12 strict JSON Schema Draft-07 Kestrel Couriers Dispatch SOP Data Objects (`sop-coldchain-409` with `ERR-409-COLDCHAIN` / `KC-88412`, `sop-biologics-3002` with `HS-3002-15`, plus realistic lexical and semantic distractors such as `sop-customs-dry-box` and `sop-coldchain-general`).
- [`agent_retrieval_demo.py`](agent_retrieval_demo.py) — Python 3.12+ CLI creating an Agent Retrieval `Collection` with server-side `vertex_embedding_config` (`text-embedding-005`, 768d, `RETRIEVAL_DOCUMENT`), ingesting all 12 Data Objects atomically via `batch_create_data_objects`, and benchmarking four retrieval modes (`Semantic-only`, `Text-only`, `Hybrid + RRF`, `Hybrid + RRF + VertexRanker`) on both exact-code (`ERR-409-COLDCHAIN`) and paraphrase (`frozen vaccine box arrived warm after customs hold`) queries. Supports `--mode dry-run` (offline, zero cost) and `--mode live` (real Google Cloud APIs).
- [`vector_search_1_compare.py`](vector_search_1_compare.py) — Side-by-side Vector Search 1.0 (`MatchingEngineIndex` / `MatchingEngineIndexEndpoint` / `HybridQuery(rrf_ranking_alpha=...)`) flow visualizer (`--show-flow`) showing all five self-managed layers, ID-only `MatchNeighbor` responses, external DB hydration, and the 7-row responsibility matrix; also supports `--live-query` against pre-warmed endpoints.
- [`vector-search-vs-agent-retrieval-card.md`](vector-search-vs-agent-retrieval-card.md) — One-page Exam Section `3.2` reference card mapping official renames, "What YOU manage" vs "What GOOGLE manages", pricing & idle costs, RRF formula, and four named Section `3.2` exam traps.
- [`test_vector_retrieval.py`](test_vector_retrieval.py) — 7 pure-stdlib unit tests validating Draft-07 schema compliance, exact RRF math (`sum(w / (k + r))`), Query 1 exact-code dense miss vs Hybrid+RRF+Rerank `#1` HIT, Query 2 paraphrase lexical decoy miss vs Hybrid+RRF+Rerank `#1` HIT, Vector Search 1.0 sparse-vector parity & ID-only hydration, output formatting, and `cleanup.sh --dry-run`.
- [`cleanup.sh`](cleanup.sh) — Safe teardown script (`--dry-run` default, `--apply` to execute) deleting Collection Indexes -> Data Objects -> Collection and enforcing strict Vector Search 1.0 `undeploy-index` -> delete `IndexEndpoint` -> delete `Index` order back to `$0.00/hr`.

## Quick start (offline, `$0.00/hr`)

Runs out of the box with Python 3 standard library only (no cloud project or billing required):

```bash
# 1. Run all 7 offline unit tests
python3 -m unittest test_vector_retrieval.py -v

# 2. Trace all 5 self-managed Vector Search 1.0 pieces & responsibility matrix
python3 vector_search_1_compare.py --show-flow

# 3. Preview the 4-mode Agent Retrieval benchmark offline
python3 agent_retrieval_demo.py --mode dry-run --action compare

# 4. Review the Exam Section 3.2 reference card and dry-run clean-up
cat vector-search-vs-agent-retrieval-card.md
./cleanup.sh --dry-run
```

## Live Google Cloud run (Python 3.12+, `google-cloud-vectorsearch`, `google-cloud-aiplatform`)

Authenticate with Application Default Credentials (`gcloud auth application-default login`), enable both `vectorsearch.googleapis.com` and `discoveryengine.googleapis.com` (required for server-side `VertexRanker` — omitting it fails `BatchSearchDataObjects` with `FAILED_PRECONDITION`), and install the SDKs in a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install google-cloud-vectorsearch google-cloud-aiplatform

export PROJECT_ID="<your-project-id>"
export LOCATION="us-central1"
export COLLECTION_ID="kestrel-dispatch-runbooks"

gcloud services enable vectorsearch.googleapis.com discoveryengine.googleapis.com --project="$PROJECT_ID"

# 1. Create the Collection with server-side auto-embeddings (0 serving VMs)
python3 agent_retrieval_demo.py --mode live --action setup --project "$PROJECT_ID" --location "$LOCATION"

# 2. Atomically ingest and auto-embed all 12 Kestrel runbooks
python3 agent_retrieval_demo.py --mode live --action ingest --project "$PROJECT_ID" --location "$LOCATION"

# 3. Run the live 4-mode retrieval comparison (Semantic, Text, Hybrid+RRF, Hybrid+RRF+VertexRanker)
python3 agent_retrieval_demo.py --mode live --action compare --project "$PROJECT_ID" --location "$LOCATION"
```

## Cost & clean-up

- **Serverless KNN by default:** Creating an Agent Retrieval `Collection` without an optional ANN Collection Index runs exact KNN over the managed Payload Database (`$0.30/GiB-mo`, `$0.06/100k` reads, `$0.18/100k` writes) with zero serving VMs (`$0.00/hr` idle). `VertexRanker` includes `80,000` free monthly ranking units.
- **Avoid always-on Vector Search 1.0 VMs when idle:** A classic `IndexEndpoint` (`e2-standard-2`) bills `~$0.094/hr` (`~$68/mo` per node) 24/7 even at zero traffic and requires `minReplicaCount >= 2` per shard for SLA.
- **Teardown:** Preview with `./cleanup.sh --dry-run`, then run `./cleanup.sh --apply` to purge all Data Objects, delete the Collection, and confirm `$0.00/hr` idle cost.

## Official documentation (verified 2026-11-26)

- **Agent Retrieval (formerly Vector Search 2.0) Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/overview
- **Collections:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/collections/collections
- **Data Objects:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/data-objects/data-objects
- **Autogenerating Embeddings:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/embeddings/autogenerating-embeddings
- **Collection Indexes:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/indexes/indexes
- **Searching for Data Objects:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/query-search/search
- **Reranking with `VertexRanker`:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/query-search/reranking
- **Migrate from Vector Search 1.0:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/migration-from-vs-1_0
- **Agent Retrieval Remote MCP Server (Preview):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/use-agent-retrieval-mcp
- **CMEK for Agent Retrieval:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/cmek
- **Classic Vector Search Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search/overview
- **About Hybrid Search (Vector Search 1.0):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search/about-hybrid-search
- **Deploy Index to Public Endpoint:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search/deploy-index-public
- **Gemini Enterprise Agent Platform Pricing:** https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
- **GEAP Product Name Changes:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/vertex-ai-name-changes
