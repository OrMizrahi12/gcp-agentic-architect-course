# Lesson 8.1 — Choose a Runtime: Agent Runtime, Cloud Run or GKE

This folder contains the local Python `3.12+` stdlib Runtime Selector CLI, programmatic 3-Step Runtime Decision Engine (`WorkloadSpec` -> `choose_runtime`), unit test suite, and Exam Section `4.2` study card for **Lesson 8.1: Choose a runtime: Agent Runtime, Cloud Run or GKE** in the *Google Cloud Certified Professional Agentic Architect* course.

All Agent Runtime (formerly Vertex AI Agent Engine / `ReasoningEngine`), Cloud Run (Services, Jobs, Worker Pools, Instances), and GKE (Autopilot & Standard, Agent Sandbox & Agent Substrate) hard ceilings, GPU caps, request timeouts, CMEK residency rules, ADK deployment behavior, and `us-central1` pricing rates were verified live against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`runtime_selector.py`](runtime_selector.py) — Python `3.12+` standard library CLI (`overview`, `limits`, `costs`, `scenarios [--id 1..6]`, `traps`) implementing the **3-Step Runtime Decision Tree** (`WorkloadSpec` -> `choose_runtime`) plus the **Gemini API-Only** self-hosting rejection guardrail across six Kestrel Couriers and enterprise scenarios (two Agent Runtime, two Cloud Run, two GKE).
- [`test_runtime_selector.py`](test_runtime_selector.py) — 6 stdlib `unittest` checks verifying all six scenario verdicts, hard-limit disqualification rules (0 GPUs on Agent Runtime, 1-GPU cap on Cloud Run, custom MCP hosting, 60-minute Service vs 7-day Job timeouts, single-region CMEK), Gemini self-hosting rejection, clean terminal formatting (`<= 76` columns), syntax (`py_compile`), and study card invariants.
- [`choose-runtime-card.md`](choose-runtime-card.md) — Concise Exam Guide Section `4.2` comparison matrix contrasting Agent Runtime, Cloud Run, and GKE, the 3-Step Runtime Decision Tree, the Gemini API-only rule, and five named Section `4.2` exam traps.

## Quick start (local, `$0.00/hr`)

```bash
# 1. Print the 3-runtime scoreboard, 3-step decision tree, and Gemini API-only rule
python3 runtime_selector.py overview

# 2. Inspect verified Section 4.2 hard ceilings (GPU, MCP, CPU/RAM, timeouts, CMEK)
python3 runtime_selector.py limits

# 3. Compare verified us-central1 pricing, free tiers, and spiky vs 24/7 traffic shapes
python3 runtime_selector.py costs

# 4. List all 6 Kestrel & enterprise scenarios (2 per runtime) and inspect individual traces
python3 runtime_selector.py scenarios
python3 runtime_selector.py scenarios --id 1   # Dispatch Core Support Desk -> Agent Runtime
python3 runtime_selector.py scenarios --id 2   # EU Compliance Claims -> Agent Runtime (Single Region + CMEK)
python3 runtime_selector.py scenarios --id 3   # Internal Customs MCP -> Cloud Run Service (--ingress=internal)
python3 runtime_selector.py scenarios --id 4   # Gemma 4 1x L4 + 3h Batch -> Cloud Run Service + Job
python3 runtime_selector.py scenarios --id 5   # 70B 4x H100 + gVisor -> GKE (Autopilot/Std + gVisor)
python3 runtime_selector.py scenarios --id 6   # 24/7 Stateful Fleet + Mesh -> GKE + Compute CUDs

# 5. Review all 5 named Section 4.2 runtime exam traps
python3 runtime_selector.py traps

# 6. Run all 6 unit tests
python3 -m unittest -v test_runtime_selector.py
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (100% Python `3.12+` standard library offline decision workbench; zero cloud resources provisioned and zero cleanup required).

## Official documentation (verified 2026-11-26)

- **Cloud Architecture Center — Choose Agentic AI Architecture Components:** https://docs.cloud.google.com/architecture/choose-agentic-ai-architecture-components
- **Gemini Enterprise Agent Platform — Agent Runtime Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/runtime
- **Gemini Enterprise Agent Platform — Deploy an Agent:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/deploy-an-agent
- **Gemini Enterprise Agent Platform — Runtime Contract:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/runtime-contract
- **Gemini Enterprise Agent Platform — Optimize & Scale:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/optimize-and-scale
- **Gemini Enterprise Agent Platform — Locations & CMEK Residency:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/agent-locations
- **Gemini Enterprise Agent Platform — Pricing:** https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
- **Cloud Run — Host AI Agents:** https://docs.cloud.google.com/run/docs/ai-agents
- **Cloud Run — Host MCP Servers:** https://docs.cloud.google.com/run/docs/host-mcp-servers
- **Cloud Run — Configure GPU for Services:** https://docs.cloud.google.com/run/docs/configuring/services/gpu
- **Cloud Run — Request & Task Timeouts:** https://docs.cloud.google.com/run/docs/configuring/request-timeout
- **Cloud Run — Pricing:** https://cloud.google.com/run/pricing
- **GKE — AI Agent Workloads (Agent Sandbox & Agent Substrate):** https://docs.cloud.google.com/kubernetes-engine/docs/concepts/machine-learning/agent-workloads
- **GKE — Pricing:** https://cloud.google.com/kubernetes-engine/pricing
- **Agent Development Kit (ADK) — Deployment Guide:** https://adk.dev/deploy/
