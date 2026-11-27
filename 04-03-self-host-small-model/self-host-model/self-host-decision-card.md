# Lesson 4.3: Self-Host a Small Model Inside Your Network (Section 3.1)

## 1. Self-Hosting Runtimes vs Managed MaaS (Verified 2026-11-26)

| Option             | Private Path        | GPU / Billing (us-central1) |
|--------------------|---------------------|-----------------------------|
| Cloud Run GPU      | --ingress=internal  | 1x L4 $0.67/hr active;      |
| (scale-to-zero)    | + IAM OIDC token    | $0.00/hr idle; max 1 GPU    |
| Agent Platform PSC | PSC forwarding rule | g2-std-4 L4 $0.81/hr 24/7   |
| (dedicated private)| + OAuth2 token      | (~$593/mo idle!); multi-GPU |
| GKE Autopilot/Std  | ClusterIP / Int LB  | L4/H100/B200/TPU + CUDs;    |
| (vLLM / Quickstart)| + Workload Identity | multi-GPU tensor parallel   |
| Managed Gemini /   | Regional endpoint + | Per-token PAYG, $0 idle,    |
| Partner/Open MaaS  | VPC-SC + CMEK       | zero GPU ops (API-only)     |

## 2. When Self-Hosting IS vs IS NOT the Exam Answer

SELF-HOST IS REQUIRED WHEN:
- Strict private-VPC / zero-external-API mandate: weights and inference
  must execute inside customer-controlled VPC, PSC endpoint, or GKE.
- Custom fine-tuned, LoRA, or quantized open weights (Gemma 4, Llama, Qwen)
  or custom pre/post-processing container logic.
- Frozen weights required to avoid SaaS model deprecation windows.
- Sustained, predictable high utilization where reserved/CUD GPUs beat
  per-token MaaS pricing.

SELF-HOST IS NOT REQUIRED WHEN:
- Prompt only asks for VPC-SC, CMEK, or data residency with "least
  operational overhead" -> Managed Gemini or Google-managed MaaS wins!
- Traffic is low or spiky with standard weights -> 24/7 GPU burns $593+/mo.

## 3. Private Security & Tuning Rules (Cloud Run + PSC)

- Cloud Run evaluates --ingress=internal at the network perimeter BEFORE
  IAM: external callers get HTTP 404 even with a valid OIDC identity token.
- Never use static API keys: fetch short-lived OIDC ID tokens (Cloud Run)
  or OAuth2 access tokens (Agent Platform PSC) via google.auth / metadata.
- Set Cloud Run --concurrency equal to vLLM --max-num-seqs (or up to 2x)
  so Cloud Run scales out instead of queuing requests inside vLLM.
- Cloud Run GPU auto-grants 3 L4 GPUs (or 3,000 milliGPU RTX PRO 6000)
  ONLY with --no-gpu-zonal-redundancy (~56% cheaper than zonal redundancy).
- PSC endpoints: projectAllowlist is IMMUTABLE (must include own project);
  unidirectional only; undeploy models BEFORE deleting the endpoint!

## 4. Four Named Section 3.1 Exam Traps

TRAP 1 - Self-hosting solely for VPC-SC + CMEK + least ops:
  Managed Gemini (regional) and Google-managed MaaS already meet VPC-SC
  and CMEK with zero GPU ops; self-hosting adds GPU ops and idle spend.

TRAP 2 - One-click dedicated public endpoint inside VPC-SC:
  Model Garden --use-dedicated-endpoint is PUBLIC and does NOT support
  VPC-SC. Use a Dedicated Private Endpoint (PSC) instead. Tuned Gemini
  and self-deployed partner models only support shared public endpoints.

TRAP 3 - Idle GPU burn and zonal redundancy defaults:
  A 24/7 Agent Platform g2-standard-4 L4 costs $0.81293/hr (~$593/mo)
  idle. On Cloud Run GPU, omitting --no-gpu-zonal-redundancy costs ~56%
  more ($1.05/hr vs $0.67/hr GPU) and hits 0 default quota.

TRAP 4 - Cloud Run 1-GPU cap and Gemini hosting lock:
  Cloud Run allows at most 1 GPU per container instance (use GKE or Agent
  Platform for multi-GPU tensor parallelism / H100 / TPUs). You can NEVER
  host or serve Gemini models on Cloud Run or GKE.
