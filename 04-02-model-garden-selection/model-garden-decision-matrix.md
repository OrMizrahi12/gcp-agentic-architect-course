# Model Garden Decision Matrix (Lesson L4.2 — Exam Section 3.1)

Facts and pricing verified live on **2026-11-26** against official Google Cloud
documentation (`Model Garden`, `Cloud Architecture Center`, `Agent Platform Pricing`).

---

## 1. Model Garden's 3 Deployment Categories

| Dimension | First-Party Managed (Gemini) | Partner & Open MaaS (`API Service`) | Self-Deployed Open Models |
|---|---|---|---|
| **Examples (live 2026-11-26)** | Gemini 4 Neon/Carbon/Hydrogen/Argon, 3.8 Flash, 3.5/3.1 Flash-Lite, Embeddings, Veo | **Partner:** Claude 5.5 (Haiku/Sonnet/Opus), Mistral 3, Grok 4.7, GPT 6.x (Preview), Meta Muse; **Open MaaS:** Gemma 4 26B, Llama 4 Maverick/Scout, DeepSeek-V4.1-Flash, GLM 5.2, gpt-oss 120B | Gemma 4 / 3, Llama 4, Mistral, Qwen, DeepSeek, Hugging Face via vLLM, Hex-LLM, SGLang, TGI, TensorRT-LLM |
| **Hosting Runtime** | Agent Platform API only (**cannot** run on Cloud Run or GKE) | Agent Platform API (`aiplatform.googleapis.com`; distinguish Google-managed vs vendor-managed e.g. `claude.googleapis.com`) | Agent Platform Dedicated/Private Endpoint, **Cloud Run GPU** (scales to zero), or **GKE** |
| **Billing Unit** | Pay-per-token (Global base; Non-global `+10%`) or **Provisioned Throughput** (regional GSUs) | Pay-per-token via Cloud Billing (Marketplace entitlement; `+10%` non-global where applicable) or PT (regional only) | Pay-per-GPU/TPU-hour (`g2-standard-4` L4 = `$0.81293/hr` ≈ `$593/mo` 24/7 in `us-central1`) or per-second active on Cloud Run GPU (`$0.0001867/s`) |
| **Idle Cost** | **`$0/hr`** (PAYG) | **`$0/hr`** (PAYG) | **Runs 24/7** on Dedicated Endpoint / GKE unless scaled to zero on Cloud Run GPU |
| **GPU / Serving Ops** | Zero | Zero | Medium (Agent Platform prebuilt container / Cloud Run) to High (GKE / custom vLLM) |
| **Custom Weights / LoRA** | Supervised tuning only (no weight export) | Standard weights only (self-deployed partner models forbid weight export & require shared public endpoint) | **Full control:** custom weights, LoRA adapters, quantization, custom pre/post containers |
| **Security & VPC** | VPC-SC, CMEK (regional only — NOT `global`), data residency, Model Armor, native ADK Grounding/Memory | Google-managed MaaS keeps GCP IAM (`roles/aiplatform.user`), Cloud Billing, DPA (no third-party sharing), VPC-SC & FedRAMP High (Claude); needs `roles/consumerprocurement.entitlementManager` | **Private Endpoint (PSC / VPC peering)** inside your VPC (required under VPC-SC — 1-click public endpoints fail under VPC-SC!), single-tenant isolation, zero vendor deprecation risk |
| **Enablement & Billing Catches** | `aiplatform.googleapis.com`; post-Nov-16 `$300` Free Trial excludes Agent Platform for new/newly upgraded accounts | Per-project Marketplace entitlement (`24–48 h` for Claude); `$300` Free Trial excludes partner MaaS; `gcloud ai model-garden models list` prints catalog, NOT entitlements | Compute/GPU quota required (`g2-standard` / Cloud Run 3,000 milliGPU default); Hugging Face Hub checkpoints auto-scanned (unsafe blocked) |

---

## 2. Large vs Small Model Selection & Model Routing

Source: Cloud Architecture Center — *Choose your agentic AI architecture components* (LU `2026-11-05`).

| Model Tier | Representative Models | Best Agentic Tasks | Cost & Latency Shape |
|---|---|---|---|
| **Small / Lite (SLM)** | `Gemini 3.5 Flash-Lite` (`$0.30/$2.50`), `Gemini 3.1 Flash-Lite` (`$0.25/$1.50`), `Claude Haiku 5.5` (`$0.10/$0.50`), `Gemma 4 26B MaaS` (`$0.15/$0.60`), small self-deployed Gemma/Llama | High-volume intent routing, classification, PII scrubbing, deterministic JSON extraction, edge / sub-200 ms steps | Lowest `$/1M` tokens or single-L4 GPU footprint; minimal latency |
| **Large / Frontier (LLM)** | `Gemini 4 Neon` (`$3/$15`), `Gemini 4 Carbon` (`$2/$10` intro; `$4/$20` Dec 1, 2026), `Claude Sonnet 5.5` (`$2/$10`), `Claude Opus 5.5` (`$4/$20`) | Core orchestrator, ambiguous multi-step planning, policy adjudication, deep code generation, nuanced synthesis | Higher `$/1M` tokens and thinking latency; reserve for complex reasoning |

**Model Routing (Cascading) Impact — Kestrel Dispatch (`500K req/mo`, `800 in / 200 out` tokens):**
- **All Frontier (`Gemini 4 Neon`):** **`$2,700.00/mo`** (~1,800 ms average latency).
- **85% `Gemini 3.5 Flash-Lite` + 15% `Gemini 4 Neon`:** **`$719.50/mo`** (~410 ms average latency) — **`73.4%` lower cost** with full frontier quality on escalations!
- **ADK implementation:** Model tiering via `AgentTool` delegation (large orchestrator + Flash/Lite sub-agents) or experimental `RoutedLlm`.

---

## 3. Central Governance Controls in Model Garden

- **`vertexai.allowedModels` (Org Policy):** Allow or deny specific `publishers/PUBLISHER/models/MODEL_NAME:ACTION` (`predict`, `deploy`, `tune`) across org/folder/project (max 500 rules; must name each model; explicit deny wins).
- **`vertexai.allowedPartnerModelFeatures` (Org Policy):** Controls partner `web_search` and `structured_outputs` (**denied by default** in org-owned projects!).
- **`constraints/gcp.restrictEndpointUsage` (Org Policy):** Blocks the `global` endpoint when regional residency is mandatory.
- **Hugging Face Scanning:** Unsafe checkpoints (malware, unsafe pickle files, Keras Lambda layers, embedded secrets) are automatically blocked from Model Garden deployment.

---

## 4. Four Named Section 3.1 Exam Traps

1. **Trap 1 — "Open weights are free, so self-deploying is cheaper" (on low/spiky traffic):**
   - **Why wrong:** A single 24/7 NVIDIA L4 dedicated endpoint (`g2-standard-4`, `us-central1`) costs **`$593.44/mo`** (and **`$1,068.19/mo`** for a 2-node HA pair with 1-yr CUD) whether idle or busy — **16× more** than `Gemini 3.5 Flash-Lite` (`$37/mo`) at 50K req/mo.
   - **Right answer:** Use pay-per-token MaaS (or **Cloud Run GPU** scale-to-zero if custom containers are needed) for low/bursty workloads; self-deploy 24/7 endpoints only when sustained volume crosses break-even (~800K–1.4M req/mo) or custom weights/VPC isolation require it.
2. **Trap 2 — Picking self-deployed open models solely for VPC-SC + "least operational overhead":**
   - **Why wrong:** Managed Gemini and Google-managed Partner MaaS already satisfy VPC-SC, Cloud Audit Logs, IAM, and enterprise compliance with **zero GPU operations** — AND Model Garden 1-click public endpoints don't even work inside VPC-SC (you must configure a **private endpoint** with PSC).
   - **Right answer:** Pick managed Gemini (or Google-managed Partner MaaS) for least ops + VPC-SC; pick self-deployed private endpoints when the scenario requires **custom weights/LoRA, single-tenant VPC network isolation, or zero vendor deprecation risk**.
3. **Trap 3 — Assuming every Partner MaaS model works in any region or on `$300` Free Trial credits:**
   - **Why wrong:** Partner MaaS requires per-project Marketplace entitlement (`roles/consumerprocurement.entitlementManager`, up to `24–48 h` for Claude), regional availability is restricted (Claude 5+ runs on `global`/`us`/`eu` only, NOT single-region `us-east5`; non-global endpoints add `+10%`; Provisioned Throughput is regional-only), and the `$300` Free Trial credit excludes partner MaaS and Marketplace.
   - **Right answer:** Verify endpoint availability, `+10%` non-global pricing, Marketplace entitlement, and paid billing account; never confuse Google-managed Agent Platform MaaS with vendor-managed offerings (like Anthropic-managed `claude.googleapis.com`).
4. **Trap 4 — Sending every sub-agent step to one giant frontier model (or trying to host Gemini on Cloud Run / GKE):**
   - **Why wrong:** Running a frontier reasoning model for deterministic extraction/routing multiplies cost and latency by ~3–10×; and per Google's Architecture Center, **you cannot host or serve Gemini models on Cloud Run or GKE** (Gemini is API-only on Agent Platform).
   - **Right answer:** Cascade a small/lite model for routine routing/extraction into a large reasoning model only for ambiguous escalations; use Cloud Run GPU or GKE strictly for **open or custom containerized models**.
