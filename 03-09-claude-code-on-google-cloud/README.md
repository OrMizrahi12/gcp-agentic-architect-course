# Lesson 3.9 — Claude Code on Google Cloud

This folder contains the standalone environment template, stdlib-only preflight validator, Kestrel Dispatch sample workspace, unit test suites, Exam Guide Section 2.1 reference card, and cleanup script for **Lesson 3.9: Claude Code on Google Cloud** in the *Google Cloud Certified Professional Agentic Architect* course.

All environment variables, pinned GA Claude 5.5 snapshot IDs (`claude-sonnet-5-5`, `claude-opus-5-5`, `claude-haiku-5-5`), single-region endpoint rules (`us-east5` serves Claude 4.6 and earlier only), interactive `/status` and `/setup-vertex` behavior, customization parity (`CLAUDE.md`, `.claude/skills/`, `.mcp.json`), and the side-by-side separation between **Google-managed Agent Platform** and **Anthropic-managed Claude Models on Google Cloud** were verified against Claude Code `v2.1.332` and official documentation on **November 26, 2026**.

## Files in this kit

- [`vertex-claude.env.example`](vertex-claude.env.example) — Ready-to-copy environment template for Google-managed Agent Platform (`CLAUDE_CODE_USE_VERTEX=1`, `ANTHROPIC_VERTEX_PROJECT_ID`, `CLOUD_ML_REGION="global"`, pinned GA Claude 5.5 model IDs, optional `VERTEX_REGION_CLAUDE_*` and prompt-caching toggles, plus a commented Anthropic-managed contrast block).
- [`verify_vertex_claude_env.py`](verify_vertex_claude_env.py) — Stdlib-only preflight validator checking offering selection, project ID, region/endpoint compatibility (including single-region vs. Claude 5+ rejection and silent `us-east5` fallback warnings), pinned model IDs (`@YYYYMMDD` vs. `-YYYYMMDD` vs. 4.6+ dateless snapshots), deprecated `ANTHROPIC_SMALL_FAST_MODEL`, shutdown models (`claude-sonnet-4-5@20250929`), local Application Default Credentials (`--skip-adc` for offline CI), and optional live Agent Platform endpoint probing (`--probe-live`).
- [`test_verify_vertex_claude_env.py`](test_verify_vertex_claude_env.py) — 9 offline unit tests covering Google-managed, Anthropic-managed, single-region rejection of Claude 5.5, pre-4.6 `@YYYYMMDD` vs. `-YYYYMMDD` validation, deprecated/shutdown checks, and temporary-home ADC detection.
- [`offerings-comparison.md`](offerings-comparison.md) — Quick-reference card comparing Google-managed Agent Platform vs. Anthropic-managed Claude on Google Cloud, mapping Claude Code vs. Google Antigravity, and summarizing three recurring Exam Guide Section 2.1 traps.
- [`cleanup.sh`](cleanup.sh) — Safe cleanup helper (`--dry-run`, `--apply`, and `--unset-only`) that removes local scratch caches and `vertex-claude.env`, prints `unset` commands for your active shell, and confirms `$0.00/hr` idle cost.
- [`kestrel-sample-task/`](kestrel-sample-task/) — Self-contained Kestrel Couriers Dispatch parcel routing module and Claude Code workspace:
  - [`kestrel-sample-task/sla_router.py`](kestrel-sample-task/sla_router.py) — Pure-Python parcel SLA router (`ParcelRequest`, `DispatchRoute`, `route_parcel`) with intentional duplicated surcharge branches for inspection or test-backed refactoring.
  - [`kestrel-sample-task/test_sla_router.py`](kestrel-sample-task/test_sla_router.py) — 6 unit tests covering ground, express, same-day, cold-chain, hazmat compliance signoff, and input validation contracts.
  - [`kestrel-sample-task/TASK.md`](kestrel-sample-task/TASK.md) — Repeatable headless `claude -p` inspection and test-backed refactor prompts.
  - [`kestrel-sample-task/CLAUDE.md`](kestrel-sample-task/CLAUDE.md) — Project workspace rules (mirroring `AGENTS.md`).
  - [`kestrel-sample-task/.claude/skills/kestrel-sla-check/SKILL.md`](kestrel-sample-task/.claude/skills/kestrel-sla-check/SKILL.md) — Project skill bundle (mirroring `.agents/skills/`).
  - [`kestrel-sample-task/.mcp.json.example`](kestrel-sample-task/.mcp.json.example) — Project MCP server configuration template using RFC 2606 `.invalid` placeholder URL.

## Prerequisites

- A Google Cloud project with a **paid billing account** (e.g., `kestrel-paa-lab`). The `$300` Free Trial credit excludes partner Model-as-a-Service models, Google Cloud Marketplace, and post-November 16, 2026 Agent Platform usage.
- `gcloud` CLI authenticated with `roles/aiplatform.user` (grants `aiplatform.endpoints.predict`) and Application Default Credentials (`gcloud auth application-default login`).
- Per-project Claude model enablement in **Model Garden** (Google Cloud Marketplace entitlement; clicking **Enable** / **Request access** can take 24–48 hours for initial approval — verify the card shows **View Code**).
- Claude Code CLI (`claude`; Anthropic-managed requires `v2.1.307+`).
- Python 3.10+ (stdlib only for the validator and all 15 unit tests).

## Quick start

### 1. Run offline unit tests and validator (`$0.00` cloud spend)

```bash
# Run all 9 preflight validator tests
python3 -B -m unittest discover -v

# Run all 6 Kestrel Dispatch parcel router tests
python3 -B -m unittest discover -s kestrel-sample-task -v

# Validate the example env template offline (no ADC or network needed)
python3 -B verify_vertex_claude_env.py --env-file vertex-claude.env.example --skip-adc
```

### 2. Verify Google Cloud API, IAM, ADC, and Model Garden entitlement

```bash
export PROJECT_ID="kestrel-paa-lab"   # Replace with your GCP project ID

gcloud services enable aiplatform.googleapis.com --project="$PROJECT_ID"
gcloud projects get-iam-policy "$PROJECT_ID" \
  --flatten="bindings[].members" \
  --filter="bindings.role:roles/aiplatform.user" \
  --format="table(bindings.role,bindings.members)"

gcloud auth application-default login
```

Open **Vertex AI / Agent Platform -> Model Garden** in the Google Cloud Console and confirm `claude-sonnet-5-5` and `claude-haiku-5-5` display **View Code** for your project (`gcloud ai model-garden models list` prints the public catalog rather than per-project Marketplace entitlements).

### 3. Catch the single-region vs. Claude 5+ mismatch, then load pinned `global`

```bash
# Deliberate mismatch: Claude 5+ is NOT served on single-region us-east5
CLAUDE_CODE_USE_VERTEX=1 \
ANTHROPIC_VERTEX_PROJECT_ID="$PROJECT_ID" \
CLOUD_ML_REGION="us-east5" \
ANTHROPIC_MODEL="claude-sonnet-5-5" \
python3 -B verify_vertex_claude_env.py

# Copy the template, set your project ID if needed, source it, and re-verify
cp vertex-claude.env.example vertex-claude.env
source vertex-claude.env
python3 -B verify_vertex_claude_env.py
```

### 4. Verify interactive `/status`, live endpoint probe, and headless `claude -p`

```bash
cd kestrel-sample-task

# Optional interactive check: inside Claude Code run /status (or /setup-vertex to write ~/.claude/settings.json)
claude

# Inspect the headless task contract, auth status, and live Agent Platform endpoint
cat TASK.md
claude --version && claude auth status --text
python3 -B ../verify_vertex_claude_env.py --probe-live

# Confirm all 6 router tests pass before any automated refactor
python3 -B -m unittest discover -s . -v

# Once your project has non-zero global RPM quota in Cloud Quotas, run headless claude -p:
claude -p "Inspect sla_router.py and summarize how surcharges and hazmat signoff work in 3 bullets. Do not edit files."
```

> **Quota note:** On a newly enabled project, `--probe-live` confirms valid ADC OAuth and global routing (`aiplatform.googleapis.com`) and may return `HTTP 429 RESOURCE_EXHAUSTED` if `global_online_prediction_requests_per_base_model` is still at `0` RPM. Request/allocate RPM in **IAM & Admin -> Quotas & System Limits** before running live `claude -p` prompts.

### 5. Review customization parity and Section 2.1 exam card

```bash
# Inspect Claude Code vs. Antigravity file parity inside kestrel-sample-task/
head -n 5 CLAUDE.md .claude/skills/kestrel-sla-check/SKILL.md .mcp.json.example

# Review Google-managed vs. Anthropic-managed comparison and 3 named exam traps
cd ..
cat offerings-comparison.md
```

### 6. Clean up (`$0.00/hr` idle)

```bash
./cleanup.sh --dry-run
./cleanup.sh --apply
eval "$(./cleanup.sh --unset-only)"
```

## Cost & cleanup

- **Pay-as-you-go pricing:** On `global`, `claude-sonnet-5-5` bills per token (`$2` / MTok input, `$10` / MTok output) with 5-minute prompt caching enabled by default. Multi-region (`us`, `eu`) and single-region endpoints carry a `+10%` premium on Claude 4.5+.
- **Idle infrastructure cost:** `$0.00/hr` — this lab deploys zero persistent VMs, endpoints, or clusters.
- Run `./cleanup.sh --apply` and `eval "$(./cleanup.sh --unset-only)"` to remove local caches, delete `vertex-claude.env`, and unset all Claude/Vertex environment variables from your shell.

## Official documentation (verified 2026-11-26)

- **Claude Code on Google Cloud's Agent Platform (Vertex AI):** https://code.claude.com/docs/en/google-vertex-ai
- **Claude Code with Claude Models on Google Cloud (Anthropic-managed):** https://code.claude.com/docs/en/claude-models-on-google-cloud-anthropic-managed
- **Claude Code Environment Variables:** https://code.claude.com/docs/en/env-vars
- **Claude Code Memory, Skills, and MCP:** https://code.claude.com/docs/en/memory · https://code.claude.com/docs/en/skills · https://code.claude.com/docs/en/mcp
- **Claude Models on Google Cloud (Overview & Offering Comparison):** https://platform.claude.com/docs/en/build-with-claude/claude-models-on-google-cloud/overview
- **Claude Models Overview (GA Pinned Snapshots):** https://platform.claude.com/docs/en/about-claude/models/overview
- **Anthropic's Claude on Google Cloud (Google-managed):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/partner-models/claude
- **Anthropic-managed Claude on Google Cloud (GCP Docs):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/partner-models/claude/anthropic-managed
- **Partner Model Deprecations:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/deprecations/partner-models
- **Google Cloud Free Program (Exclusions):** https://docs.cloud.google.com/free/docs/free-cloud-features
