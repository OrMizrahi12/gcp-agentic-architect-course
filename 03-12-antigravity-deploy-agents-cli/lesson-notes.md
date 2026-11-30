# Lesson 3.12 Study Notes — From Antigravity to a Deployed Agent with Agents CLI

**Course:** Google Cloud Certified Professional Agentic Architect  
**Module:** Module 3 — Coding Agents, Skills, MCP & Sandboxes  
**Exam Guide Mapping:** Section 2.2 (*Use Agents CLI with Antigravity to build, scale, govern, and optimize deployed agents*)  
**CLI & Docs Verified:** `google-agents-cli v1.16.0` (November 26, 2026)

---

## 1. End-to-End Lifecycle Driven by Antigravity

With the seven `google-agents-cli-*` skills installed in Antigravity (Lesson 3.11), one shared contract connects every phase from local prototype to governed Google Cloud runtime:

1. **Spec (`Phase 0`, `google-agents-cli-workflow`):** Author `.agents-cli-spec.md` defining purpose, tools (`lookup_parcel`, `check_refund_eligibility`), constraints (never auto-approve refunds `>= $50`, never touch billing/payment accounts), deployment target (`agent_runtime` in `us-east1`), and success criteria. Together with `agents-cli-manifest.yaml`, this forms the **Agents CLI lifecycle spec** read by all downstream commands.
2. **Build (`Phase 1–2`, `scaffold` + `adk-code`):**
   - `agents-cli create kestrel-dispatch -a adk_python -d agent_runtime --region us-east1 --bq-analytics --prototype -y --skip-checks` scaffolds ~60 production files with built-in A2A support.
   - Keep `root_agent.name` (`kestrel_dispatch`) synchronized between `app/agent.py` and `agents-cli-manifest.yaml` so Cloud Trace links every span accurately.
   - Smoke-test locally with `agents-cli run "Where is parcel KST-4821 right now?"` (boots a temporary local FastAPI server over ADK streaming and stops automatically). Use `--start-server` / `--stop-server` for warm multi-turn sessions, or `agents-cli playground` for the visual dev UI.
3. **Evaluate / Optimize (`Phase 3`, `google-agents-cli-eval`):**
   - `agents-cli eval metric list` displays 17 built-in Gen AI Evaluation Service metrics (`TOOL_USE_QUALITY`, `GROUNDING`, `HALLUCINATION`, `SAFETY`, `MULTI_TURN_TASK_SUCCESS`, etc.).
   - `agents-cli eval run --dataset ... --config ... --fail-under kestrel_policy_check=1.0` chains `eval generate` + `eval grade`, writes JSON and HTML reports under `artifacts/grade_results/`, and exits `1` on threshold failure.
   - Iterate with `eval compare` (regression diffing), experimental `eval analyze` (clustering failures), and experimental `eval optimize` (GEPA prompt tuning for ADK Python).
4. **Scale / Deploy (`Phase 4`, `google-agents-cli-deploy`):**
   - Always preview first with `agents-cli deploy --project "$PROJECT_ID" --region us-east1 --dry-run` — it executes **live read-only checks** against your Google Cloud APIs and IAM permissions before printing the deployment plan.
   - Deploy with scale-to-zero defaults (`--min-instances 0 --max-instances 4 --cpu 1 --memory 4Gi --concurrency 8`), which provisions a dedicated **Agent Identity** principal, writes `deployment_metadata.json` (`remote_agent_runtime_id`, `deployment_target`, `is_a2a`), and registers the agent card in **Agent Registry**.
   - Verify remotely via `agents-cli run --url "https://us-east1-aiplatform.googleapis.com/v1/$REMOTE_ID" --mode adk "..."`.
   - Automate staging-to-production promotion using `agents-cli infra cicd` (Cloud Build or GitHub Actions with Workload Identity Federation — zero long-lived keys in Git).
5. **Govern & Publish (`Phase 5`, `google-agents-cli-publish` + `deploy`):**
   - **Deploy != Publish:** `agents-cli deploy` creates a private cloud endpoint; `agents-cli publish gemini` registers a deployed text-based agent in an existing Gemini app (`--list` inspects apps first).
   - **Registration protocol by target:** Agent Runtime defaults to `--registration-type adk` (native `:streamQuery` via `deployment_metadata.json`); Cloud Run and GKE publish via `a2a` only (`--agent-card-url`, requiring `roles/run.servicesInvoker` for the Discovery Engine service agent on Cloud Run).
   - **Fleet & security flags:** Agent Runtime deployments auto-register in **Agent Registry** (`gcloud agent-registry agents list`). Attach Secret Manager entries with `--secrets`, existing Agent Gateways with `--agent-gateway-ingress` / `--agent-gateway-egress`, and Cloud KMS customer-managed encryption keys with `--key` (on initial create).
6. **Observe (`Phase 7`, `google-agents-cli-observability`):**
   - **No `observe`, `logs`, or `trace` CLI subcommand exists in `v1.16.0`.**
   - Telemetry operates across **two independent tiers**:
     - **Tier 1 (Cloud Trace spans):** `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=NO_CONTENT` and `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false` keep raw prompt/response payloads out of trace spans by default.
     - **Tier 2 (GCS / BigQuery completions & analytics):** Terraform (`infra single-project --apply` run *before* first deploy) configures `LOGS_BUCKET_NAME` + completion upload hooks independently of trace span settings, while `create --bq-analytics` enables structured BigQuery Agent Analytics (`v_llm_response`).

---

## 2. Exam Section 2.2 Four-Verb Matrix (`v1.16.0`)

| Exam 2.2 Verb | Verified Commands & Flags | Bundled Skills | Google Cloud Services |
|---|---|---|---|
| **Build** | `create` (`--bq-analytics`, `-y`), `scaffold enhance/upgrade`, `install`, `lint`, `playground`, `run` | `workflow`, `scaffold`, `adk-code` | ADK, Gemini, FastAPI + built-in A2A |
| **Scale** | `deploy` (`--dry-run`, `--no-wait`, `--status`, `--list`, `--min-instances`, `--memory`, `--concurrency`), `infra cicd` | `deploy` | Agent Runtime, Cloud Run, GKE, Cloud Build / GitHub Actions (WIF) |
| **Govern** | `publish gemini` (`--list`, `--registration-type adk\|a2a`), `deploy` (`--agent-identity`, `--secrets`, `--agent-gateway-*`, `--key`, `--iap`), `infra single-project`, `gcloud agent-registry` | `publish`, `deploy` | Gemini app, Agent Registry, Agent Identity, Secret Manager, Agent Gateway, Cloud KMS, IAP |
| **Optimize** | `eval run` (`generate` + `grade`, `--fail-under`), `eval metric list`, `eval compare`, experimental `eval analyze` / `eval optimize`, `create --bq-analytics`, `run/playground --otel-to-cloud` | `eval`, `observability` | Gen AI Evaluation Service, Cloud Trace, Cloud Logging, BigQuery Agent Analytics, GCS completions |

---

## 3. Architectural Target Decision (Kestrel Dispatch)

- **Choice:** **Agent Runtime** (`-d agent_runtime`) over Cloud Run or GKE as the default deployment target for Kestrel Dispatch.
- **Why:** Scales to zero at idle (`--min-instances 0`), automatically provisions per-agent **Agent Identity** and **Agent Registry** catalog entries, and publishes natively to Gemini over `adk` (`:streamQuery`) without managing a Kubernetes cluster or manual A2A card hosting.

---

## 4. Key Terms

| Term | Definition |
|---|---|
| **Agents CLI lifecycle spec** | `.agents-cli-spec.md` and `agents-cli-manifest.yaml` — the shared contract Antigravity and `agents-cli` read across scaffold, eval, deploy, and trace naming. |
| **Deployment metadata** | `deployment_metadata.json`, written automatically by `agents-cli deploy` with the Agent Runtime resource ID, target, and A2A status for `publish gemini`. |
| **Two-tier telemetry** | Cloud Trace spans (`NO_CONTENT` by default) versus Terraform-managed GCS and BigQuery prompt-response completion uploads. |

---

## 5. Five Exam Section 2.2 Lifecycle Traps

1. **Treating `deploy` as `publish`:** `agents-cli deploy` ships a private endpoint; `agents-cli publish gemini` is the separate governance step that exposes it to Gemini users (`adk` `:streamQuery` on Agent Runtime; `a2a` only on Cloud Run and GKE).
2. **Running `infra single-project --apply` after your first `deploy`:** Terraform must provision infrastructure *before* the first deploy because it cannot take over an imperatively created Agent Runtime.
3. **Leaving secrets in `.env`:** `agents-cli deploy` copies every entry in project-root `.env` into deployed containers across all three targets — store secrets in Secret Manager and bind them via `--secrets`.
4. **Hunting for an `observe` command or conflating telemetry tiers:** There is no `observe`, `logs`, or `trace` subcommand, and `NO_CONTENT` on Cloud Trace spans does *not* disable Terraform's independent `LOGS_BUCKET_NAME` completion uploads to GCS/BigQuery.
5. **Passing CLI sizing flags to GKE or raising concurrency without memory:** GKE rejects `--cpu`, `--memory`, and `--min-instances` on the CLI (sized in Terraform + HPA); generated Terraform sets `min_instances = 1` (`4` vCPU, `8Gi`) rather than CLI's scale-to-zero default; raising `--concurrency` without increasing `--memory` triggers OOM crashes.

---

## 6. Self-Check Recall Question

**Question:** Which verified `agents-cli` commands cover **Build**, **Scale**, **Govern**, and **Optimize**, and why is there no `observe` subcommand?  
**Answer:** `create` and `run` cover **Build**; `deploy` and `infra cicd` cover **Scale**; `publish gemini` plus Agent Identity, `--secrets`, `--agent-gateway-*`, and `--key` cover **Govern**; and `eval run` paired with `--bq-analytics` and Cloud Trace cover **Optimize** — there is no `observe` subcommand because observability wires through scaffolding (`--bq-analytics`), OpenTelemetry (`--otel-to-cloud` / Cloud Trace), and Terraform (`infra single-project`).
