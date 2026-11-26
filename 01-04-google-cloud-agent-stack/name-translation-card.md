# Lesson 1.4: Google Cloud Agent Stack & Name Translation Card

Exam: Google Cloud Certified Professional Agentic Architect
Verified against official Google Cloud docs: 2026-11-25
Scope: All 28 in-scope exam tools (Exam Guide, p. 4) + CX Agent Studio (1.1)
       and Claude Code on Google Cloud (2.1).

---

## 1. Five-Layer Architectural Map (All 28 In-Scope Tools)

Organize study notes by layer, not alphabetically. Each exam scenario tests
which layer owns a constraint.

### Layer 1: Low-Code & Business (Section 1, ~13%)
1.  **Gemini Enterprise** (enterprise apps, assistant, data connectors)
2.  **Workflow Builder** *(formerly Agent Designer)*
3.  **Agent Search** *(formerly Vertex AI Search)*
+   *CX Agent Studio* (Section 1.1; evolution of Dialogflow CX state flows)

### Layer 2: Coding Agents (Section 2, ~17%)
4.  **Antigravity (CLI, SDK, App)** (coding agent, skills, rules, hooks, plugins)
5.  **Skill Registry** (shared private repository of reusable agent skills)
6.  **Agents CLI in Agent Platform** (scaffold, eval, deploy, publish lifecycle CLI)
7.  **Model Context Protocol (MCP) servers** (standardized tool servers)
+   *Claude Code on Google Cloud* (Section 2.1; plus Cloud Workstations & GKE sandboxes)

### Layer 3: Build Custom Agents & Data (Section 3, ~33%)
8.  **Gemini LLMs** (Google's proprietary frontier and Flash models)
9.  **Model Garden** (partner MaaS like Claude, plus self-deployed open models)
10. **Agent Development Kit (ADK)** (open-source code framework for custom agents)
11. **Agentic protocols (A2A, MCP)** (MCP for tools; Agent2Agent for peer agents)
12. **RAG Engine** (managed end-to-end RAG ingestion, chunking, and retrieval)
13. **Agent Retrieval and Vector Search** (Agent Retrieval = formerly Vector Search 2.0)
14. **Cloud Storage** (binary files, artifacts, staging, media)
15. **Firestore** (document data, user preferences, conversation history)
16. **Cloud SQL** (relational transactional data, ADK DatabaseSessionService)
17. **BigQuery** (enterprise analytics, BigQuery Agent Analytics plugin)
18. **Memorystore for Redis** (low-latency in-memory session state)
    *(Paired with Agent Platform Sessions & Memory Bank for managed state/memory.)*

### Layer 4: Scale, Deploy & Optimize (Section 4, ~22%)
19. **Agent Runtime** *(formerly Vertex AI Agent Engine)*
20. **Cloud Run** (serverless containerized agents and streamable HTTP MCP servers)
21. **Google Kubernetes Engine (GKE)** (full infra control, Agent Sandbox on GKE)
22. **Gen AI evaluation service** (offline/online rubrics, golden sets, autoraters)
23. **Google Cloud Observability (Cloud Logging and Cloud Trace)** (logs & spans)

### Layer 5: Govern & Secure (Section 5, ~15%)
24. **Agent Identity** (per-agent SPIFFE identity; pairs with PAB policies)
25. **Agent Registry** (central catalog of agents, MCP servers, tools, and skills)
26. **Agent Gateway** (central ingress/egress traffic enforcement and tracking)
27. **Model Armor** (prompt and response safety/injection screening, no code change)
28. **Sensitive Data Protection** *(formerly Cloud DLP)* (PII inspection & redaction)

> **Four Agent Platform Pillars:** **Gemini Enterprise Agent Platform** (formerly
> Vertex AI Platform) groups Layers 3–5 into **Build**, **Scale**, **Govern**,
> and **Optimize**.

---

## 2. Former-to-Current Name Translation Table

| Former Name (Older Docs / CLI) | Current Exam-Guide Name         | Legacy Sighting               |
|--------------------------------|---------------------------------|-------------------------------|
| Vertex AI / Vertex AI Platform | Gemini Enterprise Agent Platform| `aiplatform.googleapis.com`   |
| Vertex AI Agent Engine         | Agent Runtime                   | `adk deploy agent_engine`     |
| Agent Engine Sessions / Memory | Agent Platform Sessions / Memory| `reasoningEngines/<id>`       |
| Vertex AI Search               | Agent Search                    | `discoveryengine.googleapis`  |
| Google Agentspace              | Gemini Enterprise               | `discoveryengine.agentspace*` |
| Agent Designer                 | Workflow Builder                | `/docs/agent-designer`        |
| Vertex AI Vector Search 2.0    | Agent Retrieval                 | `/build/vector-search-2/`     |
| Vertex AI Vector Search (1.0)  | Vector Search                   | `MatchingEngineIndex`         |
| Vertex AI Gen AI Eval Service  | Gen AI evaluation service*      | Agent Platform Evals table    |
| Agent Starter Pack (archived)  | Agents CLI in Agent Platform    | `-d agent_engine` -> runtime  |
| Dialogflow CX (evolution)      | CX Agent Studio                 | Flow-based agents (pages)     |
| Cloud DLP                      | Sensitive Data Protection       | `dlp.googleapis.com`          |

*\*Exam guide & eval docs: **Gen AI evaluation service**; rename table: **Agent Platform Evals**.*

## 3. Named Exam Trap
Seeing `adk deploy agent_engine`, `AGENT_ENGINE_ID`, `reasoningEngines`, `Vertex AI Search`,
or `CLAUDE_CODE_USE_VERTEX=1` does **not** mean a separate product. Translate the legacy
slug back to **Agent Runtime**, **Agent Search**, or **Gemini Enterprise Agent Platform**.
