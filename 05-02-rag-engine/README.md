# Lesson 5.2 — RAG Engine: a Managed Pipeline

This folder contains the standalone Kestrel Couriers policy documents, end-to-end Vertex AI RAG Engine + ADK `2.15.1` pipeline demo (`RagManagedDb` corpus creation, Cloud Storage staging + `128/25` chunking import, `RagRetrievalConfig` cosine distance filtering + Discovery Engine `RankService` reranking, and solo `VertexAiRagRetrieval` wrapped in `AgentTool`), Exam Section `3.2` architecture & exam reference card, stdlib unit test suite (`8` tests), and mandatory cloud teardown script (`Spanner Unprovisioned` -> `$0.00/hr` idle) for **Lesson 5.2: RAG Engine: a managed pipeline** in the *Google Cloud Certified Professional Agentic Architect* course.

All RAG Engine on Gemini Enterprise Agent Platform APIs (`google-cloud-agentplatform 2.10.0`, `google-adk 2.15.1`, regional allowlist rules, `Serverless` vs `Spanner` deployment modes & `Basic`/`Scaled`/`Unprovisioned` tiers, all six vector database backends, `RagRetrievalConfig` mutually exclusive thresholds, `RankService` vs `LlmRanker`, quotas, VPC-SC/CMEK security boundaries, and US Spanner Enterprise pricing) were verified live against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`docs/kestrel_refund_and_sla_policy.md`](docs/kestrel_refund_and_sla_policy.md) — Kestrel Couriers Refund & SLA Policy (`POL-REF-2026-04`: `$150.00` standard Dispatch auto-approval cap, `$500.00` escalation, Standard Ground snowstorm exclusion).
- [`docs/kestrel_cold_chain_exceptions.md`](docs/kestrel_cold_chain_exceptions.md) — Kestrel Cold-Chain & Biologics Exceptions Policy (`POL-COLD-2026-09`: `>45 minutes` above `8°C` overrides the snowstorm exclusion and raises automated approval authority to `$750.00` with zero supervisor wait).
- [`rag_pipeline_demo.py`](rag_pipeline_demo.py) — End-to-end managed RAG Engine + ADK `2.15.1` (`gemini-3.8-flash`) CLI supporting `--step create | import | query | agent | cleanup | all` plus offline `--dry-run`.
- [`rag-engine-architecture-card.md`](rag-engine-architecture-card.md) — One-page Exam Section `3.2` quick-reference card covering Deployment Modes & Regions, 6 Vector Database Choices, Parsing/Chunking/Retrieval/Reranking/Quotas/Billing, ADK `VertexAiRagRetrieval` + `AgentTool` isolation, and 4 named Section `3.2` exam traps.
- [`test_rag_engine_lab.py`](test_rag_engine_lab.py) — 8 pure-stdlib unit tests verifying Python/Bash syntax, Kestrel policy docs, chunking config validation, cosine distance-vs-similarity conversion & exclusivity, reranker config validation, 6-backend architecture decisions, ADK single-tool `AgentTool` isolation, and dry-run/cleanup hygiene.
- [`cleanup.sh`](cleanup.sh) — Safe cloud & local cleanup script (`--dry-run` default; `--apply` deletes the RAG corpus, deletes the temporary GCS staging bucket, sets `RagEngineConfig` to Spanner `Unprovisioned`, and clears local receipts to confirm `$0.00/hr` idle cost).

## Quick start (offline, `$0.00/hr`)

Works out of the box with Python 3 standard library only (no cloud project or billing required):

```bash
# 1. Run all 8 offline unit tests
python3 -m unittest test_rag_engine_lab.py -v

# 2. Preview all five managed RAG Engine pipeline stages offline
python3 rag_pipeline_demo.py --dry-run --step all

# 3. Review the Exam Section 3.2 reference card and dry-run cleanup
cat rag-engine-architecture-card.md
./cleanup.sh --dry-run
```

## Live Google Cloud run (Python 3.12+, `google-adk`, `google-cloud-agentplatform`)

Authenticate with Application Default Credentials (`gcloud auth application-default login`), enable `aiplatform.googleapis.com` and `discoveryengine.googleapis.com` on your lab project, and pick an open region with no new-project allowlist (`us-west1` or `us-east5` open Preview; `europe-west3` or `europe-west4` open GA):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install google-adk google-cloud-agentplatform

export GOOGLE_CLOUD_PROJECT="<your-project-id>"
export RAG_LOCATION="us-west1"

# 1. Provision a RagManagedDb (KNN) corpus pinned to text-embedding-005
python3 rag_pipeline_demo.py --step create --location "$RAG_LOCATION" --json-out live-create.json
source .rag_corpus.env

# 2. Stage Kestrel policies to GCS and import with 128-token / 25-overlap chunking
python3 rag_pipeline_demo.py --step import --json-out live-import.json

# 3. Compare baseline top_k=5 vs distance < 0.26 vs Discovery Engine RankService reranking
python3 rag_pipeline_demo.py --step query --json-out live-query.json

# 4. Run the grounded ADK Dispatch coordinator (VertexAiRagRetrieval isolated in AgentTool)
python3 rag_pipeline_demo.py --step agent --json-out live-agent.json

# 5. Mandatory teardown: delete corpus, GCS bucket, and unprovision Spanner -> $0.00/hr
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & mandatory Spanner teardown

- **Spanner mode billing:** Default `RagManagedDb` runs on Spanner Enterprise (`Basic` at `100` processing units `~$0.12/hr` US; `Scaled` `1–10` nodes `$1.23–$12.30/hr`). Deleting individual corpora does **not** stop Spanner billing — always run `./cleanup.sh --apply` (which calls `UpdateRagEngineConfig` to set Spanner to **`Unprovisioned`**) when finished to bring idle cost back to **`$0.00/hr`**.
- **Per-use pipeline fees:** Default parsing and fixed-length chunking are free; embeddings (`text-embedding-005`), Layout Parser, LLM Parser, and Discovery Engine `RankService` bill per use.

## Official documentation (verified 2026-11-26)

- **RAG Engine Overview & Regions:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/rag-overview
- **Deployment Modes (Serverless vs Spanner):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/deployment-modes
- **Spanner Mode & Tiers:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/spanner-mode
- **Serverless Mode (`us-central1`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/serverless-mode
- **Vector Database Choices:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/vector-db-choices
- **Use `RagManagedDb`:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/use-ragmanageddb-with-rag
- **Use `RagManagedVertexVectorSearch` (VS 2.0):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/use-rag-managed-vertex-ai-vector-search
- **Data Ingestion & Sources:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/use-data-ingestion
- **Fine-Tune RAG Transformations & Parsers:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/fine-tune-rag-transformations
- **Retrieval & Ranking (`RagRetrievalConfig`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/retrieval-and-ranking
- **RAG Engine Billing:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/rag-engine-billing
- **RAG Engine Quotas:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/quotas#rag-engine-quotas
- **ADK Knowledge Engine / `VertexAiRagRetrieval`:** https://adk.dev/integrations/knowledge-engine/
- **ADK Built-in Tool Limitations:** https://adk.dev/tools/limitations/
