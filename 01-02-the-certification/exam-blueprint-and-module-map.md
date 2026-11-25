# Exam Blueprint, 28 In-Scope Tools, and Course Module Map

## 1. Five Exam Sections → Course Modules

| Exam Section | Weight | Official Scope Focus | Course Coverage |
|---|---:|---|---|
| **Section 1:** Building agents using low-code tools | **~13%** | State-based workflows, Gemini Enterprise Workflow Builder, CX Agent Studio, system instructions, prompt templates, Agent Search | **Module 2** |
| **Section 2:** Using coding agents for application development | **~17%** | Coding agents with MCP servers, custom skills, Antigravity, Claude Code on Google Cloud, secure sandboxes (GKE, Cloud Workstations, Antigravity), refactoring/patching, plugins/hooks/rules/subagents, Agents CLI | **Module 3** |
| **Section 3:** Developing custom agents | **~33%** | Language model selection (LLM vs. SLM, self-hosted vs. SaaS, OSS vs. proprietary), ADK, sessions & Memory Bank, RAG pipelines & Vector Search / Agent Retrieval, MCP & A2A protocols, multi-agent orchestration (parallel, sequential, graph workflows) | **Modules 4, 5, and 6** |
| **Section 4:** Evaluating and deploying agentic workflows | **~22%** | Test sets (golden data, edge cases), ADK evaluation, Gen AI evaluation service, custom autoraters, continuous evaluation, deployment runtimes (Agent Runtime, Cloud Run, GKE), Cloud Logging & Trace, troubleshooting & cost optimization | **Modules 7 and 8** |
| **Section 5:** Securing and governing agentic workflows | **~15%** | OAuth 2.0 tool auth, Principal Access Boundary (PAB) policies with Agent Identity, Agent Gateway traffic monitoring & identity propagation, Agent Registry, Model Armor, Sensitive Data Protection (SDP), human-in-the-loop (HITL) | **Module 9** |
| **Both Parts (Part 1 MCQs + Part 2 Labs)** | **100%** | Timed scenario multiple-choice strategy + two scenario-based hands-on lab rehearsals | **Module 10 + Extra Simulations** |

> **Key takeaway:** **Section 3 (~33%)** and **Section 4 (~22%)** together account for **~55%** of the exam. Building, orchestrating, evaluating, and deploying custom agents is the core of the role.

---

## 2. All 28 In-Scope Tools (Official Exam Guide, Page 4)

1. Agent Development Kit (ADK)
2. Agent Gateway
3. Agent Identity
4. Agent Registry
5. Agent Retrieval and Vector Search
6. Agent Runtime (formerly Agent Engine)
7. Agent Search (formerly Vertex AI Search)
8. Agentic protocols (e.g., Agent2Agent [A2A] and MCP)
9. Agents CLI in Agent Platform
10. Antigravity (CLI, SDK, App)
11. BigQuery
12. Cloud Run
13. Cloud SQL
14. Cloud Storage
15. Firestore
16. Gemini Enterprise
17. Gemini LLMs
18. Gen AI evaluation service
19. Google Cloud Observability (Cloud Logging and Cloud Trace)
20. Google Kubernetes Engine (GKE)
21. Memorystore for Redis
22. Model Armor
23. Model Context Protocol (MCP) servers
24. Model Garden
25. RAG Engine
26. Sensitive Data Protection
27. Skill Registry
28. Workflow Builder (formerly Agent Designer)

---

## 3. Google Skills Learning Path vs. Full Exam Guide

Google's official learning path (`skills.google/paths/4525`) contains **8 optional courses (~27.5 hours total)** and explicitly notes that it is intended as a **"starting point."**

**Included in the learning path titles:**
- Understand Google Cloud Agents (8h)
- Agentic Strategy: Discover, Design, and Prototype (3h)
- Optimize Agent Behavior
- Build Agent Skills with Google
- Engineer AI Agents with Agent Development Kit (ADK) (1h 45m, Skill badge)
- Build AI Agents with Enterprise Databases (4h)
- AgentOps: Operationalize AI Agents on Google Cloud
- Model Armor: Securing AI Deployments

**Major exam-guide topics omitted from the learning path titles (taught hands-on in this course):**
1. **Agent Gateway** (Module 9)
2. **Agent Identity** (Modules 5 & 9)
3. **Principal Access Boundary (PAB)** (Module 9)
4. **Agent Registry** (Modules 5 & 9)
5. **Workflow Builder** (Module 2)
6. **Claude Code on Google Cloud** (Module 3)
7. **Coding-agent sandboxes** (Module 3)
8. **Graph workflows** (Module 6)
