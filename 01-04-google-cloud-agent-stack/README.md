# Lesson 1.4 — The Google Cloud Agent Stack (How the Pieces Fit)

This folder contains the companion study reference for **Module 1, Lesson 4: The Google Cloud agent stack and its new names**.

## Files included

- `name-translation-card.md` — One-page architectural map placing all **28 in-scope exam tools** (plus **CX Agent Studio** and **Claude Code on Google Cloud**) onto five layers, paired with a former-to-current Google Cloud name translation table and the legacy CLI/API exam trap.

## How to use this reference while studying

1. **Read Section 1 (Five-Layer Architectural Map)** whenever you meet an unfamiliar tool name in an exam scenario. First identify which layer owns the job:
   - **Layer 1 (Low-Code & Business, Section 1 ~13%):** Gemini Enterprise, Workflow Builder, Agent Search (+ CX Agent Studio)
   - **Layer 2 (Coding Agents, Section 2 ~17%):** Antigravity (App, CLI, SDK), Skill Registry, Agents CLI in Agent Platform, MCP servers (+ Claude Code on Google Cloud)
   - **Layer 3 (Build Custom Agents & Data, Section 3 ~33%):** Gemini LLMs, Model Garden, ADK, A2A & MCP, RAG Engine, Agent Retrieval and Vector Search, plus Cloud Storage, Firestore, Cloud SQL, BigQuery, and Memorystore for Redis
   - **Layer 4 (Scale, Deploy & Optimize, Section 4 ~22%):** Agent Runtime, Cloud Run, GKE, Gen AI evaluation service, Google Cloud Observability (Cloud Logging and Cloud Trace)
   - **Layer 5 (Govern & Secure, Section 5 ~15%):** Agent Identity, Agent Registry, Agent Gateway, Model Armor, Sensitive Data Protection
2. **Use Section 2 (Name Translation Table)** whenever an older tutorial, console sidebar, or CLI command shows a former Vertex AI or Dialogflow name.
3. **Watch for Section 3 (Named Exam Trap):** Seeing `adk deploy agent_engine`, `AGENT_ENGINE_ID`, `reasoningEngines/<id>`, `Vertex AI Search`, or `CLAUDE_CODE_USE_VERTEX=1` does not indicate a separate product — translate them back to **Agent Runtime**, **Agent Search**, and **Gemini Enterprise Agent Platform**.

## Print or view cleanly in a terminal

```bash
cat name-translation-card.md
```

## Official references (verified November 25, 2026)

- [Official Professional Agentic Architect Exam Guide (PDF)](https://services.google.com/fh/files/misc/professional_agentic_architect_exam_guide_english.pdf)
- [Gemini Enterprise Agent Platform Overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/overview)
- [Gemini Enterprise Agent Platform Name Changes](https://docs.cloud.google.com/gemini-enterprise-agent-platform/vertex-ai-name-changes)
- [Workflow Builder Overview](https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder)
- [CX Agent Studio Overview](https://docs.cloud.google.com/gemini-enterprise-cx/cx-agent-studio)
- [Google Antigravity Documentation](https://antigravity.google/docs/overview/)
- [Agent Runtime Overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/runtime)
- [Agent Gateway Overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/agent-gateway-overview)
- [Agent Identity Overview](https://docs.cloud.google.com/iam/docs/agent-identity-overview)
- [Agent Registry Overview](https://docs.cloud.google.com/agent-registry/overview)
- [Model Armor Overview](https://docs.cloud.google.com/model-armor/overview)
- [Sensitive Data Protection Overview](https://docs.cloud.google.com/sensitive-data-protection/docs/sensitive-data-protection-overview)
- [ADK Deploy to Agent Runtime](https://adk.dev/deploy/agent-runtime/deploy/)
