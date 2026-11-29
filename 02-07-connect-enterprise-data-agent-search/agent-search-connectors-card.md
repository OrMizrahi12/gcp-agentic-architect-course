# Exam Section 1.2 Card: Agent Search Data Stores & Connectors

Module 2 · Lesson 2.7 (`Connect enterprise data with Agent Search`)
API: `discoveryengine.googleapis.com` (former name: Vertex AI Search)
Checked against official Google Cloud docs: `2026-11-26`

## 1. Data Store Types (One Data Type Per Store)

```text
+------------------+--------------------+----------------------------------+
| Data Store Type  | Source / API Flag  | Key Configuration & Limits       |
+------------------+--------------------+----------------------------------+
| Unstructured     | Cloud Storage      | contentConfig=CONTENT_REQUIRED   |
| (PDF/HTML/DOCX/  | (or Drive / BQ     | <=200 MB/file, <=100k files/run  |
| TXT/PPTX/XLSX)   | metadata table)    | Digital, OCR (500p), or Layout   |
|                  |                    | Parser + chunking (100-500 tok)  |
+------------------+--------------------+----------------------------------+
| Structured       | BigQuery, Cloud    | contentConfig=NO_CONTENT         |
| (Tables / Rows / | SQL, NDJSON in GCS | JSON Schema: searchable (str),   |
| JSON records)    | (<2 GB, <1 MB/row) | indexable, retrievable (<=50 ea) |
|                  |                    | keyPropertyMapping: title, etc.  |
+------------------+--------------------+----------------------------------+
| Third-Party SaaS | SharePoint, Jira,  | Connector store + per-entity     |
| Connectors       | Confluence, Slack, | data stores; GA + Preview list;  |
|                  | ServiceNow, Drive  | Ingestion OR Federated mode      |
+------------------+--------------------+----------------------------------+
```

## 2. Ingestion vs Federated Connectors (Module 2 Core Trap!)

```text
+---------------------+------------------------+---------------------------+
| Criterion           | Ingestion (Data Sync)  | Federated Connector       |
+---------------------+------------------------+---------------------------+
| Data copied to GCP? | YES (indexed + ACLs)   | NO (zero GCP data copy)   |
| Freshness           | Scheduled sync delay   | Real-time per-turn query  |
| Search quality      | Hybrid/semantic +      | Third-party native search |
|                     | cross-store ranking    | + SaaS API latency/caps   |
| Complex PDF OCR     | Full Layout Parser     | Limited (SharePoint docs) |
| Auth flow           | Crawler creds / OAuth  | Caller OAuth (Auth Code)  |
| Query egress rule   | Stays inside GCP       | Sends live query to SaaS! |
+---------------------+------------------------+---------------------------+
```

Quick 4-Constraint Decision Matrix:
- "Zero third-party data copied into GCP" -------------------> **FEDERATED**
- "Sub-second hybrid ranking across 500k PDFs + Confluence" -> **INGESTION**
- "SaaS strict rate limit + slow native search" -------------> **INGESTION**
- "Real-time second-by-second ServiceNow state, 0 lag" ------> **FEDERATED**

## 3. Enterprise Data Store vs Workflow Builder Uploaded Knowledge

```text
+-----------------------+------------------------+-------------------------+
| Capability            | Uploaded Knowledge     | Agent Search Data Store |
+-----------------------+------------------------+-------------------------+
| Context / scale       | Full-file load/turn;   | Chunked RAG index;      |
|                       | 20 MB, 100 files,      | <=100k files/import,    |
|                       | 800,000 token cap      | 10 GiB free storage     |
| Live sync             | None (static snapshot) | Scheduled / Federated   |
| Source ACLs           | None                   | Per-user ACLs (L2.8)    |
| Grounded citations    | Prompt-only            | Extractive + scores     |
+-----------------------+------------------------+-------------------------+
```

## 4. Multi-Data-Store Blended Search & Immutable Rules

- **Location match:** App and ALL attached stores MUST share one immutable
  location (`global`, `us`, or `eu`). Cross-region attach fails immediately!
- **Regional residency (`us`/`eu`):** Requires `SEARCH_TIER_ENTERPRISE` +
  regional endpoint (`us-discoveryengine.googleapis.com`).
- **Generative grounding:** Enable `SEARCH_ADD_ON_LLM` for summaries,
  follow-ups, inline citations, and `[0, 1]` grounding support scores.
- **API patch quirk:** Single-store app blocks `engines.patch`; blended app
  must keep `>= 2` stores via API (console converts single <-> multi).
- **CMEK rule:** All stores in one blended app must share the same CMEK key.
- **Pricing & cleanup:** Free tier 10,000 queries/mo + 10 GiB storage;
  Standard `$1.50/1k`, Enterprise `$4.00/1k`. Run `bash cleanup.sh` to
  delete engine first, then stores (`$0.00/hr` idle).
