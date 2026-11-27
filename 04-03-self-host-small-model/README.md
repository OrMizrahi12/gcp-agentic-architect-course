# Lesson 4.3 — Self-Host a Small Model Inside Your Network

This folder contains the standalone Google Cloud self-hosted open-model lab for Kestrel Couriers' private customs & PII triage desk (`kestrel-gemma4-private`), private VPC perimeter proof (`HTTP 404` outside VPC vs `HTTP 200` inside VPC), ADK `LlmAgent` + `LiteLlm` IAM-token wiring, Agent Platform Private Service Connect (PSC) & GKE exam-parity commands, 10 stdlib unit tests, Exam Section `3.1` decision card, and mandatory `$0.00/hr` GPU cleanup script for **Lesson 4.3: Self-host a small model inside your network** in the *Google Cloud Certified Professional Agentic Architect* course.

All Google Cloud Run GPU, Private Service Connect, Model Garden, GKE vLLM, pricing, quota, and ADK `LiteLlm` facts were verified against official Google Cloud and ADK documentation on **November 26, 2026**.

## Files in this kit

- [`self-host-model/deploy_private_model.sh`](self-host-model/deploy_private_model.sh) — Deploys `google/gemma-4-E4B-it` (ungated 4B-effective-parameter open weights) in Google's prebuilt vLLM Gemma 4 container on **Cloud Run internal GPU** (`1× NVIDIA L4`, `--ingress=internal`, `--no-allow-unauthenticated`, `--no-gpu-zonal-redundancy`, `--concurrency=8` matching `--max-num-seqs=8`, `$0.67/hr` active GPU, `$0.00/hr` idle); provisions the temporary `e2-micro` VPC runner (`--mode vpc-runner`) with Private Google Access and `roles/run.invoker`; and prints verified exam-parity commands for **Agent Platform Dedicated Private Endpoint (PSC)** (`--mode vertex-psc`) and **GKE Autopilot/Standard with vLLM** (`--mode gke`).
- [`self-host-model/kestrel_private_agent.py`](self-host-model/kestrel_private_agent.py) — Kestrel Dispatch private customs & PII triage agent calling `/v1/chat/completions` with short-lived Google Cloud IAM bearer tokens (OIDC identity token for Cloud Run, OAuth2 access token for Agent Platform PSC — zero static API keys). Supports `--probe-public` (verifies `HTTP 404 -> BLOCKED_AT_PERIMETER_BEFORE_IAM` from outside the VPC), `--show-adk` (prints exact ADK `LlmAgent` + `LiteLlm` wiring), and `--self-test` (local `127.0.0.1` loopback verification with `$0` cloud spend).
- [`self-host-model/test_private_agent.py`](self-host-model/test_private_agent.py) — 10 zero-dependency stdlib unit tests spinning up an in-process mock vLLM server on `127.0.0.1` to verify `/v1/chat/completions` payload shape, Bearer header enforcement, fenced JSON extraction, PII leak detection, `HTTP 404` perimeter probe handling, URL/audience normalization, ADK snippet & decision-card formatting (`<= 76` chars), shell syntax & dry-runs, undeploy-before-delete cleanup order, and secret hygiene.
- [`self-host-model/self-host-decision-card.md`](self-host-model/self-host-decision-card.md) — Exam Section `3.1` cheat sheet contrasting Cloud Run GPU, Agent Platform PSC, GKE vLLM, and Managed Gemini / MaaS, listing the 4 required self-hosting triggers, private security & concurrency rules, and 4 named Section `3.1` exam traps.
- [`self-host-model/cleanup.sh`](self-host-model/cleanup.sh) — Mandatory teardown script (`--dry-run` default, `--apply` to execute) deleting the Cloud Run GPU service and temporary VPC runner VM, demonstrating the Agent Platform rule to run `gcloud ai endpoints undeploy-model` **before** `gcloud ai endpoints delete`, removing optional PSC/Artifact Registry resources, and verifying `$0.00/hr` idle cost.

## Quick start (offline, `$0.00/hr`)

```bash
cd self-host-model

# 1. Run all 10 stdlib unit tests (no API calls, no GPU spend)
python3 -m unittest test_private_agent.py -v

# 2. Run local 127.0.0.1 loopback triage verification
python3 kestrel_private_agent.py --self-test

# 3. Preview Cloud Run internal GPU and Agent Platform PSC commands
./deploy_private_model.sh --dry-run
./deploy_private_model.sh --mode vertex-psc --dry-run
./deploy_private_model.sh --mode gke --dry-run

# 4. Print ADK LlmAgent + LiteLlm wiring and preview cleanup
python3 kestrel_private_agent.py --show-adk
./cleanup.sh --dry-run
```

## Live Google Cloud run (`europe-west4` / Tier 1 L4 region)

Authenticate with `gcloud auth login` and set your project (`export GOOGLE_CLOUD_PROJECT="your-project-id"` and `export GCP_REGION="europe-west4"`).

```bash
cd self-host-model

# 1. Deploy Gemma 4 E4B privately on Cloud Run internal GPU (1x L4, scale-to-zero)
./deploy_private_model.sh --mode cloud-run

# 2. Export the service URL and prove --ingress=internal blocks outside callers (HTTP 404)
export KESTREL_PRIVATE_MODEL_URL="$(gcloud run services describe kestrel-gemma4-private \
  --project="${GOOGLE_CLOUD_PROJECT}" --region="${GCP_REGION:-europe-west4}" \
  --format='value(status.url)')/v1"
python3 kestrel_private_agent.py --probe-public

# 3. Enable Private Google Access + launch temporary e2-micro VPC runner
./deploy_private_model.sh --mode vpc-runner

# 4. Copy the agent into the VPC and run live private inference (HTTP 200, 0 static keys, 0 raw PII)
gcloud compute scp kestrel_private_agent.py kestrel-vpc-runner:~ \
  --project="${GOOGLE_CLOUD_PROJECT}" --zone="${GCP_REGION:-europe-west4}-a" --quiet
gcloud compute ssh kestrel-vpc-runner \
  --project="${GOOGLE_CLOUD_PROJECT}" --zone="${GCP_REGION:-europe-west4}-a" --quiet \
  --command="python3 kestrel_private_agent.py --base-url ${KESTREL_PRIVATE_MODEL_URL}"

# 5. Mandatory cleanup back to $0.00/hr idle
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & cleanup

- **Offline unit tests, `--self-test`, and `--dry-run`:** `$0.00/hr` (zero API calls, zero cloud resources).
- **Live Cloud Run L4 run:** Active non-zonal L4 GPU billing (`$0.67/hr` active in Tier 1 regions, `$0.00/hr` idle when scaled to zero) plus a temporary `e2-micro` VM (`< $0.01/hr`). Always run `./cleanup.sh --apply` immediately after testing to delete both resources and confirm zero active GPU endpoints (`$0.00/hr` idle).
- **Agent Platform PSC note:** `--mode vertex-psc` intentionally prints verified reference commands instead of deploying an always-on `g2-standard-4` L4 (`$0.81293/hr`, `~$593/mo` idle) automatically. When tearing down a live Agent Platform endpoint, always run `gcloud ai endpoints undeploy-model` before `gcloud ai endpoints delete`.

## Official documentation (verified 2026-11-26)

- **Run agents with Gemma 4 models on Cloud Run (vLLM + ADK `LiteLlm`):** https://docs.cloud.google.com/run/docs/run-gemma-on-cloud-run
- **Configure GPU for Cloud Run services (L4, RTX PRO 6000, auto-quota, zonal redundancy):** https://docs.cloud.google.com/run/docs/configuring/services/gpu
- **Restrict network endpoint ingress for Cloud Run (`--ingress=internal`):** https://docs.cloud.google.com/run/docs/securing/ingress
- **Cloud Run pricing:** https://cloud.google.com/run/pricing
- **Choose an endpoint type (Dedicated Public vs PSC Private vs VPC Peering):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/machine-learning/predictions/choose-endpoint-type
- **Dedicated private endpoints with Private Service Connect (PSC):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/machine-learning/predictions/private-service-connect
- **Overview of self-deployed models & open models serving options:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/open-models/choose-serving-option
- **Serve Gemma open models using GPUs on GKE with vLLM:** https://docs.cloud.google.com/kubernetes-engine/docs/tutorials/serve-gemma-gpu-vllm
- **Choose your agentic AI architecture components:** https://docs.cloud.google.com/architecture/choose-agentic-ai-architecture-components
- **ADK vLLM & LiteLLM integration:** https://adk.dev/agents/models/vllm/index.md
