# Lesson 5.1 — How Retrieval Works: Chunking, Embeddings, Similarity & Reranking

This folder contains the standalone Kestrel Couriers Operations & Refund Policy Handbook, four-experiment Python retrieval lab (chunking & overlap, Google Cloud Embeddings API + asymmetric `task_type` + Matryoshka Representation Learning & manual L2 normalization, Cosine vs Dot Product vs Euclidean L2 equivalence, and Discovery Engine stateless Ranking API cross-encoder reranking), Exam Section `3.2` engineering reference card, stdlib unit test suite, and zero-cost local clean-up script for **Lesson 5.1: How retrieval works: chunking, embeddings, hybrid search and reranking** in the *Google Cloud Certified Professional Agentic Architect* course.

All active Google Cloud embedding models (`gemini-embedding-001`, `gemini-embedding-2` GA April 2026, `text-embedding-005`, `text-multilingual-embedding-002`, `multimodalembedding@001`), asymmetric `task_type` pairings (`RETRIEVAL_DOCUMENT` / `RETRIEVAL_QUERY` / `QUESTION_ANSWERING` vs `SEMANTIC_SIMILARITY`), Vector Search distance recommendations (`DOT_PRODUCT_DISTANCE + UNIT_L2_NORM`), RAG Engine chunking defaults (`1,024` tokens / `256` overlap), and Discovery Engine Ranking API limits & pricing (`RankServiceClient`, `default_ranking_config`, `semantic-ranker-default@latest` -> `semantic-ranker-default-005`, `1,000` records/call, `1,024` tokens/record, `< 100 ms`, `$1.00 / 1,000 queries` up to 100 docs) were verified live against official documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_handbook.md`](kestrel_handbook.md) — ~1,780-word Kestrel Couriers Operations & Refund Policy Handbook (`KC-OPS-402`, 8 sections), including Section 4 Exception 4.2 (`$50` cold-chain hazmat auto-refund override -> Bio-Safety Desk up to `$2,500`) plus overlapping `$50` distractors in Sections 2, 5, and 6.
- [`retrieval_by_hand.py`](retrieval_by_hand.py) — Python 3.12+ script implementing all 4 controlled retrieval experiments live against Google Cloud Embeddings (`google-genai`, `GOOGLE_GENAI_USE_ENTERPRISE=TRUE`) and Discovery Engine Ranking API (`google-cloud-discoveryengine` `RankServiceClient`), plus a deterministic `--offline-test` mode for zero-cost local verification.
- [`retrieval-engineering-card.md`](retrieval-engineering-card.md) — One-page Exam Section `3.2` quick-reference card covering chunking trade-offs, active GA embedding models & asymmetric `task_type`, Cosine vs Dot Product vs Euclidean L2 math, two-stage Ranking API limits/pricing, and four named Section `3.2` exam traps.
- [`test_retrieval_lab.py`](test_retrieval_lab.py) — 7 pure-stdlib unit tests verifying Python/Bash syntax, handbook quality & hygiene, naive `180/0` split vs heading-aware `650/110` overlap intact, unnormalized metric divergence vs unit-L2 equivalence (`< 1e-9`), MRL non-unit norm & 4x storage savings, end-to-end Stage 2 Rank `#1` lift, and terminal width bounds.
- [`cleanup.sh`](cleanup.sh) — Safe local clean-up script (`--dry-run` default, `--apply` to remove temporary JSON receipts and `__pycache__`) confirming zero persistent cloud resources and `$0.00/hr` idle cost.

## Quick start (offline, `$0.00/hr`)

Works out of the box with Python 3 standard library only (no cloud project or API billing required):

```bash
# 1. Inspect Section 4 Exception 4.2 in Kestrel's policy handbook
sed -n '38,43p' kestrel_handbook.md | fold -s -w 74

# 2. Run all 7 offline unit tests
python3 -m unittest test_retrieval_lab.py -v

# 3. Preview all 4 retrieval experiments offline
python3 retrieval_by_hand.py --offline-test --exp all

# 4. Review the Exam Section 3.2 reference card and dry-run clean-up
cat retrieval-engineering-card.md
./cleanup.sh --dry-run
```

## Live Google Cloud run (Python 3.12+, `google-genai`, `google-cloud-discoveryengine`)

Authenticate with Application Default Credentials (`gcloud auth application-default login`), enable `aiplatform.googleapis.com` and `discoveryengine.googleapis.com` on your lab project, and install the two Google Cloud SDKs in a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install google-genai google-cloud-discoveryengine

export GOOGLE_GENAI_USE_ENTERPRISE=TRUE
export GOOGLE_CLOUD_PROJECT="<your-project-id>"
export GOOGLE_CLOUD_LOCATION="us-central1"

# Run each controlled experiment live against Google Cloud APIs
python3 retrieval_by_hand.py --exp 1 --json-out live-exp1.json
python3 retrieval_by_hand.py --exp 2 --json-out live-exp2.json
python3 retrieval_by_hand.py --exp 3 --json-out live-exp3.json
python3 retrieval_by_hand.py --exp 4 --json-out live-exp4.json
```

## Cost & clean-up

- **Serverless pay-per-request cost:** Both the Embeddings API (`gemini-embedding-001` `$0.00015 / 1K` tokens, `text-embedding-005` `$0.000025 / 1K` chars) and the Discovery Engine Ranking API (`$1.00 / 1,000` queries up to 100 docs) are completely serverless and stateless; running all four live experiments costs under `$0.01` total with zero persistent indexes, endpoints, or VMs (`$0.00/hr` idle).
- **Local clean-up:** Run `./cleanup.sh --dry-run` to preview, then `./cleanup.sh --apply` to remove temporary local JSON receipts and `__pycache__`.

## Official documentation (verified 2026-11-26)

- **Embeddings Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/embeddings
- **Get Text Embeddings:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/embeddings/get-text-embeddings
- **Text Embeddings API Reference:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/reference/models/text-embeddings-api
- **Choose an Embeddings Task Type:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/embeddings/task-types
- **Gemini Embedding 2:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/embedding-2
- **Get Multimodal Embeddings:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/embeddings/get-multimodal-embeddings
- **Matryoshka (MRL) Normalization Guide:** https://ai.google.dev/gemini-api/docs/embeddings.md.txt
- **Vector Search Index Distance Configuration:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search/configuring-indexes
- **Fine-Tune RAG Transformations:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/fine-tune-rag-transformations
- **Discovery Engine Ranking API:** https://docs.cloud.google.com/generative-ai-app-builder/docs/ranking
- **RAG Engine Retrieval and Ranking:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/retrieval-and-ranking
- **Agent Retrieval Reranking (`VertexRanker`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/query-search/reranking
- **Embeddings & Model Pricing:** https://cloud.google.com/model-garden/pricing
- **Agent Search & Ranking API Pricing:** https://cloud.google.com/generative-ai-app-builder/pricing
