# Lesson 4.11 — Exam Drill: Models, ADK, Sessions and Memory

Module 4 capstone drill covering **Exam Guide Section 3.1** (Models & Hosting, ADK Tools & Plugins, Managed Sessions & Memory Bank, Data Stores & Runtime Skills). All architectural rules and API behaviors are verified against official Google Cloud, ADK 2.15.1, and Agents CLI documentation (`2026-11-26`).

## Files in This Kit

- **`section3_1_drill.py`** — Self-contained Python 3 standard-library interactive terminal drill (no cloud account or external packages required). Walks through 5 original Section 3.1 scenarios across 6 structured elimination stages (`READ` → `CONSTRAINT` → `ELIM 1..3/3` → `VERIFIED`) plus a final `5 / 5` trap scorecard.
- **`section3-1-elimination-sheet.md`** — Printable and terminal-friendly four-layer Section 3.1 quick reference, the three-layer "Plugins" map, ADK state prefix rules, all five named Section 3.1 traps, and the full 5-question / 20-option elimination rubric with primary-source documentation links.

## Running the Drill Locally

```bash
# Interactive mode (Enter/Space: next | b: back | 1-5: jump to question | s: scorecard | q: quit)
python3 section3_1_drill.py

# Non-interactive automated preview
python3 section3_1_drill.py --auto-preview --delay 0.8

# Print the terminal-sized quick-reference tables
sed -n '11,31p' section3-1-elimination-sheet.md   # Layers 1 & 2 (Models, Hosting & ADK)
sed -n '33,53p' section3-1-elimination-sheet.md   # Layers 3 & 4 (Sessions, Memory & Skills)
```

## Four-Layer Elimination Stack

1. **Layer 1 — Model & Hosting:** Managed Gemini API (`thinking_level`, `95%` durable implicit cache on Gemini 4; API-only) vs. Cloud Run GPU (`--ingress=internal`, `$0/hr` idle, max 1 GPU/instance) vs. Agent Platform PSC private endpoint (`~$593/mo` 1x L4, VPC-SC) vs. GKE multi-GPU tensor parallelism.
2. **Layer 2 — ADK Tools & Guards:** `App(plugins=[BasePlugin])` runs globally before per-agent callbacks (`{}` still short-circuits); `OpenAPIToolset(tool_filter=..., allow_private_network_access=False)`; `AgentTool` retains caller control; never mutate `session.state` directly outside a context or event.
3. **Layer 3 — Sessions & Memory Bank:** Cloud Run/GKE without `--session_service_uri` or `GOOGLE_CLOUD_AGENT_ENGINE_ID` falls back to `InMemorySessionService`; `VertexAiSessionService` (`agentengine://`, 365-day TTL, `get_user_state()` raises `NotImplementedError`) vs. `DatabaseSessionService` (`postgresql+asyncpg://`); Memory Bank has **no default TTL** (set `ttl_config`), `PreloadMemoryTool` injects every turn vs. `LoadMemoryTool`, exact-match `scope`, and `memories.purge(force=True)`.
4. **Layer 4 — Data Stores & Runtime Skills:** `GcsArtifactService` (+ optional Bucket Lock) avoids Firestore's `1 MiB` document cap; Cloud SQL owns ACID ledgers (Memorystore RAM evicts; BigQuery is OLAP via `BigQueryAgentAnalyticsPlugin`); runtime ADK `SkillToolset` (`LAZY` default, L1/L2/L3 progressive disclosure) vs. build-time `uvx google-agents-cli setup`.
