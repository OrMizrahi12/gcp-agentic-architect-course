# Lesson 4.9 — Where Agent Data Lives: Firestore, Cloud SQL, Memorystore, BigQuery & Cloud Storage

This folder contains the local agent-data selector workbench, unit tests, and exam decision card for **Lesson 4.9: Where agent data lives** (Exam Sections **3.1** & **3.2**) in the *Google Cloud Certified Professional Agentic Architect* course.

All service limits, SLAs, ADK integrations, managed MCP endpoints, and CLI flags were verified against official public Google Cloud and ADK documentation on **November 26, 2026**.

## Files in this kit

- [`data_store_selector.py`](data_store_selector.py) — Zero-dependency Python 3.12 CLI mapping all seven Kestrel Dispatch agentic workloads across Firestore, Cloud SQL, Memorystore, BigQuery, Cloud Storage, and Managed Sessions & Memory Bank, plus the Agent Runtime / Cloud Run / GKE decision bridge, five Section 3.1 & 3.2 constraint scenarios, and five named exam traps.
- [`test_data_store_selector.py`](test_data_store_selector.py) — Unit tests verifying all seven workload mappings, five scenario verdicts and distractor eliminations, the runtime bridge, Workload 7 proof, CLI formatting bounds, and decision-card completeness.
- [`agent-data-decision-card.md`](agent-data-decision-card.md) — Exam-ready decision reference covering all five core Google Cloud data services, Managed Sessions & Memory Bank, the AlloyDB / Spanner scale-up boundary, the Runtime-to-Storage Bridge, and the five named Section 3.1 & 3.2 exam traps.

## Quick start (local, zero cloud spend)

```bash
python3 data_store_selector.py overview
python3 data_store_selector.py matrix
python3 data_store_selector.py kestrel-map
python3 data_store_selector.py kestrel-map --workload 7
python3 data_store_selector.py kestrel-map --bridge
python3 data_store_selector.py scenarios
python3 data_store_selector.py scenarios --id 4
python3 data_store_selector.py traps
python3 -m unittest -v
```

## Official Google Cloud & ADK documentation (verified 2026-11-26)

- **Cloud Architecture Center — Choose your agentic AI architecture components:** https://docs.cloud.google.com/architecture/choose-agentic-ai-architecture-components
- **Host AI agents on Cloud Run resources:** https://docs.cloud.google.com/run/docs/ai-agents
- **Firestore Native overview & editions:** https://docs.cloud.google.com/firestore/native/docs/overview
- **Firestore vector search (`find_nearest`):** https://docs.cloud.google.com/firestore/native/docs/vector-search
- **Firestore MongoDB compatibility (Enterprise):** https://docs.cloud.google.com/firestore/mongodb-compatibility/docs/overview
- **Cloud SQL for PostgreSQL overview & extensions (`pgvector`):** https://docs.cloud.google.com/sql/docs/postgres/introduction
- **AlloyDB for PostgreSQL overview:** https://docs.cloud.google.com/alloydb/docs/overview
- **Spanner instances & TrueTime external consistency:** https://docs.cloud.google.com/spanner/docs/instances
- **Memorystore for Valkey overview:** https://docs.cloud.google.com/memorystore/docs/valkey/product-overview
- **Memorystore for Redis Cluster overview:** https://docs.cloud.google.com/memorystore/docs/cluster/memorystore-for-redis-cluster-overview
- **BigQuery overview & Storage Write API:** https://docs.cloud.google.com/bigquery/docs/introduction
- **Cloud Storage overview, storage classes, Lifecycle, Bucket Lock & Object Retention Lock:** https://docs.cloud.google.com/storage/docs/introduction
- **Agent Platform Sessions & Memory Bank:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/sessions
- **Google Cloud Managed MCP Servers:** https://docs.cloud.google.com/mcp/supported-products
- **ADK Artifacts (`GcsArtifactService`):** https://adk.dev/artifacts/
- **ADK Sessions (`DatabaseSessionService`):** https://adk.dev/sessions/session/
- **ADK BigQuery Agent Analytics Plugin:** https://adk.dev/integrations/bigquery-agent-analytics/
- **ADK BigQuery Toolset:** https://adk.dev/integrations/bigquery/
- **ADK Firestore Session Service (Java):** https://adk.dev/integrations/firestore-session-service/
- **ADK Redis integration (`adk-redis`):** https://adk.dev/integrations/redis/
- **Agents CLI reference (`--session-type`, `--memory-bank`, `--bq-analytics`):** https://google.github.io/agents-cli/cli/
