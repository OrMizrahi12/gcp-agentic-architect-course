# Module 5 · Lesson 5.4 — Choose a Retrieval Service

Standalone CLI decision workbench and exam study card for **Google Cloud Certified Professional Agentic Architect — Exam Sections 3.2 and 1.2**.

## Included Files

- `retrieval_selector.py` — Standalone Python 3.10+ CLI (standard library only, zero cloud calls) implementing the six-service comparison matrix, the **five-question Retrieval Elimination Tree**, six 1-to-1 Kestrel Couriers and enterprise scenarios with explicit distractor elimination, five named Section 3.2 & 1.2 exam traps, and custom boolean-flag evaluation.
- `choose-retrieval-service-card.md` — Exam-ready written reference covering all six retrieval services (**Agent Search**, **RAG Engine**, **Agent Retrieval**, **Vector Search 1.0**, **Relational DB Vectors**, and **Memory Bank**), relational scale-up notes (`Cloud SQL pgvector -> AlloyDB ScaNN -> Spanner ANN`, plus `Firestore find_nearest`), 2026 product renames and limits, and the five named exam traps.

## Quick Start

Run any subcommand locally with Python 3.10+ (no external packages required):

```bash
# 6-service retrieval scoreboard, rename map, and Q1-Q5 decision rule
python3 retrieval_selector.py overview

# Side-by-side comparison matrix (payload model, hybrid/ACLs, cost/scale)
python3 retrieval_selector.py matrix

# Print the 5-question Retrieval Elimination Tree
python3 retrieval_selector.py decide

# Trace any built-in scenario (1 through 6) through the tree
python3 retrieval_selector.py decide --scenario 5

# Evaluate a custom constraint profile directly via CLI flags
python3 retrieval_selector.py decide --unified-hybrid
python3 retrieval_selector.py decide --saas-acls
python3 retrieval_selector.py decide --sql-acid

# List all 6 scenarios mapped 1-to-1 across all 6 services
python3 retrieval_selector.py scenarios

# Inspect a single scenario with config hook and eliminated distractors
python3 retrieval_selector.py scenarios --id 1

# Review all five named Section 3.2 & 1.2 exam traps
python3 retrieval_selector.py traps
```

## Five-Question Retrieval Elimination Tree (Stop at First YES)

1. **Q1:** Evolving per-user facts across conversations (NOT a static document corpus)? → **Memory Bank**
2. **Q2:** Must filter or join vectors atomically with live ACID SQL rows (zero sync lag)? → **Relational DB Vectors** (Cloud SQL `pgvector` / AlloyDB ScaNN / Spanner ANN; Firestore `find_nearest` for NoSQL docs)
3. **Q3:** Need turnkey SaaS connectors (SharePoint, Confluence, Jira, Drive) + per-user source ACLs + least ops? → **Agent Search** (formerly Vertex AI Search)
4. **Q4:** Want a managed file-to-chunk RAG pipeline (`import_files`, Layout/LLM parsers, 6 pluggable vector DBs)? → **RAG Engine** (Serverless fast start; Spanner Basic/Scaled for CMEK)
5. **Q5:** Want unified JSON + vectors + auto-embeddings + native Hybrid/RRF/`VertexRanker` with zero VMs? → **Agent Retrieval** (formerly Vector Search 2.0); otherwise **Vector Search (1.0)** for billion-scale BYOE ScaNN with an external payload database.
