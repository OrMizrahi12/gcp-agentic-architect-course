# Lesson 3.12 — From Antigravity to a Deployed Agent with Agents CLI

This folder contains the standalone lab scripts, golden evaluation dataset, Antigravity prompt sequence, Exam Section 2.2 reference map, and study notes for **Lesson 3.12: From Antigravity to a deployed agent with Agents CLI** in the *Google Cloud Certified Professional Agentic Architect* course.

All CLI subcommands, flags, deployment defaults, publishing modes, Agent Registry auto-registration behavior, and two-tier observability rules were verified live against **`google-agents-cli v1.16.0`** (`agents-cli`) and official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`antigravity_prompts.md`](antigravity_prompts.md) — Phase-by-phase Antigravity prompts (`Phase 0` `.agents-cli-spec.md` through `Phase 5` Govern & Observe) plus the exact underlying programmatic `agents-cli` commands.
- [`lifecycle_walkthrough.sh`](lifecycle_walkthrough.sh) — Step-by-step end-to-end walkthrough for **Kestrel Couriers' Dispatch** agent (`--step build|run|eval|deploy-dry-run|deploy|govern|observe|all`, plus `--dry-run` for a `$0.00` preview).
- [`kestrel-evalset.json`](kestrel-evalset.json) — Four-case golden evaluation dataset testing parcel tracking (`KST-4821`), under-limit refund approval (`$35`), over-limit supervisor escalation (`$240`), and out-of-scope billing refusal.
- [`build-scale-govern-optimize-map.md`](build-scale-govern-optimize-map.md) — Concise Exam Section 2.2 four-verb matrix (`Build`, `Scale`, `Govern`, `Optimize`), deployment target & publish mode matrix (`agent_runtime`, `cloud_run`, `gke`), and five recurring lifecycle exam traps.
- [`cleanup.sh`](cleanup.sh) — Safe teardown script (`--dry-run` default; `--apply` deletes deployed Agent Runtime / Cloud Run resources, optional GCS staging objects, and the local `./kestrel-dispatch` workspace back to `$0.00/hr`).
- [`lesson-notes.md`](lesson-notes.md) — Complete study notes covering the lifecycle architecture, key terms, architectural decision, exam traps, and recall check.

## Prerequisites

- [`uv` / `uvx`](https://docs.astral.sh/uv/) and `google-agents-cli v1.16.0` (`uv tool install google-agents-cli==1.16.0`, plus the 7 Antigravity skills installed in Lesson 3.11)
- Google Cloud CLI (`gcloud`) authenticated with Application Default Credentials (`gcloud auth application-default login`)
- A Google Cloud project with billing enabled (`export PROJECT_ID="<your-project-id>"`, `export REGION="us-east1"`) and Vertex AI (`aiplatform.googleapis.com`) enabled
- Python 3 (`python3`) and `curl`

## Quick start

```bash
# 0. Point at your lab project and regional target (never use global for Agent Runtime)
export PROJECT_ID="<your-project-id>"
export REGION="us-east1"

# 1. Preview every command with $0.00 spend
./lifecycle_walkthrough.sh --step all --dry-run --project "$PROJECT_ID" --region "$REGION"

# 2. Build locally: scaffold kestrel-dispatch (--bq-analytics), wire tools, install deps
./lifecycle_walkthrough.sh --step build --project "$PROJECT_ID" --region "$REGION"

# 3. Local smoke test (single-prompt agents-cli run)
./lifecycle_walkthrough.sh --step run --project "$PROJECT_ID" --region "$REGION"

# 4. List built-in metrics & run gated golden eval (--fail-under kestrel_policy_check=1.0)
./lifecycle_walkthrough.sh --step eval --project "$PROJECT_ID" --region "$REGION"

# 5. Pre-flight read-only Google Cloud API & IAM checks before deploying
./lifecycle_walkthrough.sh --step deploy-dry-run --project "$PROJECT_ID" --region "$REGION"

# 6. Deploy to Agent Runtime (scale-to-zero, Agent Identity) & verify live remote query
./lifecycle_walkthrough.sh --step deploy --project "$PROJECT_ID" --region "$REGION"

# 7. Inspect deployment_metadata.json, Gemini apps (--list), and Agent Registry auto-registration
./lifecycle_walkthrough.sh --step govern --project "$PROJECT_ID" --region "$REGION"

# 8. Inspect two-tier observability & ReasoningEngine logs
./lifecycle_walkthrough.sh --step observe --project "$PROJECT_ID" --region "$REGION"

# 9. Tear everything down back to $0.00/hr
./cleanup.sh --dry-run --project "$PROJECT_ID" --region "$REGION"
./cleanup.sh --apply --project "$PROJECT_ID" --region "$REGION"
```

## Security & cost notes

- **Never put secrets in `.env`:** `agents-cli deploy` propagates project-root `.env` entries into deployed containers across Agent Runtime, Cloud Run, and GKE. Pass sensitive credentials from Secret Manager with `--secrets ENV_VAR=SECRET_NAME`.
- **Terraform order:** When using `agents-cli infra single-project --apply`, run it **before** your first `agents-cli deploy` — Terraform cannot adopt an imperatively created Agent Runtime.
- **Lab cost:** Minimal Gemini API token usage (1 local query, 4 golden eval cases with deterministic local scoring, 1 remote query) plus brief active Agent Runtime compute (`--min-instances 0` scales to zero between requests). Always run `./cleanup.sh --apply` when finished to return ongoing spend to `$0.00/hr`.

## Official documentation (verified 2026-11-26)

- **Agents CLI Lifecycle Guide:** https://google.github.io/agents-cli/guide/lifecycle/
- **Agents CLI Command Reference:** https://google.github.io/agents-cli/cli/
- **Agents CLI Skills Reference:** https://google.github.io/agents-cli/reference/skills/
- **Agents CLI Deployment Guide:** https://google.github.io/agents-cli/guide/deployment/
- **Agents CLI Evaluation Guide:** https://google.github.io/agents-cli/guide/evaluation/
- **Agents CLI Observability Guide:** https://google.github.io/agents-cli/guide/observability/
- **Agents CLI Security Guide:** https://google.github.io/agents-cli/guide/security/
- **Agents CLI Cost Guide:** https://google.github.io/agents-cli/guide/cost/
- **Agents CLI Repository (`google/agents-cli` `v1.16.0`):** https://github.com/google/agents-cli
- **Gemini Enterprise Agent Platform — ADK Quickstart:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/agents/quickstart-adk
