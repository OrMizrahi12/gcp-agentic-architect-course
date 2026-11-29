# Lesson 3.1 — Google Antigravity: App, CLI and Python SDK

This folder contains the standalone starter code, read-only SDK verification script, exam reference matrix, and cleanup check for **Lesson 3.1: Google Antigravity: app, CLI and Python SDK** in the *Google Cloud Certified Professional Agentic Architect* course (Exam Guide Section `2.1`).

All surfaces, versions, authentication paths, IAM roles, and per-token pricing were verified against official Google Antigravity and Google Cloud documentation on **November 25, 2026**.

## Files in this kit

- [`tracking_service.py`](tracking_service.py) — Kestrel Couriers' legacy parcel tracking service (`lookup_parcel`, `update_status`, `summary_report`, and global mutable `PARCEL_LEDGER` with `KSL-1042`, `KSL-2088`, and `KSL-3105`).
- [`test_tracking.py`](test_tracking.py) — Five unit tests (`unittest` / `pytest` compatible) verifying lookup normalization, unknown ID handling, status transitions, validation errors, and exception reporting.
- [`sdk_check.py`](sdk_check.py) — Minimal **Antigravity Python SDK** (`google-antigravity`) verification script using `LocalAgentConfig(vertex=True, ...)` over Google Cloud ADC and `CapabilitiesConfig(enabled_tools=BuiltinTools.read_only())`. Supports offline `--dry-run` inspection and live runs.
- [`surfaces-and-auth-matrix.md`](surfaces-and-auth-matrix.md) — Section `2.1` exam reference card comparing the three Antigravity surfaces (**App**, **CLI**, **SDK**) + **For IDEs**, the three sign-in & billing options (**Personal Google Account**, **GCP Project Pay As You Go**, **Gemini Enterprise**), verified commands, five exam decision rules/traps, and cost/cleanup steps.
- [`cleanup.sh`](cleanup.sh) — Safe local cleanup check (`--dry-run` default, `--apply` to remove local `__pycache__` / `.pytest_cache`) verifying shell ADC variables and confirming **`$0.00/hr` idle** cloud cost.

## Prerequisites

- Python `>= 3.10` (standard library alone runs all five unit tests and `sdk_check.py --dry-run`)
- [`uv`](https://docs.astral.sh/uv/) (recommended for installing `google-antigravity` or running `pytest`)
- Google Cloud SDK (`gcloud`) and a billing-enabled Google Cloud project with `aiplatform.googleapis.com` enabled and `roles/aiplatform.user` granted (only needed for live CLI / SDK calls)

## Quick start (offline & local, `$0.00`)

```bash
# 1. Verify the Kestrel Couriers legacy tracker baseline (5/5 tests pass)
python3 -B -m unittest discover -v

# Or run with pytest via uv
uv run --with pytest pytest -q

# 2. Preview the Pay-As-You-Go Python SDK config without calling an API
python3 -B sdk_check.py --project kestrel-paa-lab --location global --dry-run

# 3. Review the Section 2.1 surfaces, auth tiers, and exam traps matrix
cat surfaces-and-auth-matrix.md

# 4. Run the cleanup verification check ($0.00/hr idle)
./cleanup.sh --dry-run
```

## Live CLI & Python SDK verification (Pay As You Go on your Google Cloud project)

```bash
# 1. Install Antigravity CLI (Linux / macOS, places binary in ~/.local/bin/agy, no sudo)
curl -fsSL https://antigravity.google/cli/install.sh | bash
agy --version

# 2. Confirm Agent Platform API and Application Default Credentials (never print ADC JSON)
export PROJECT_ID="$(gcloud config get-value project)"
gcloud services enable aiplatform.googleapis.com --project="$PROJECT_ID"
gcloud auth application-default login --project "$PROJECT_ID"

# 3. Configure headless ADC Pay As You Go (Google Cloud ToS, telemetry always off)
export AGY_ADC_AUTH=true
export GOOGLE_CLOUD_QUOTA_PROJECT="$PROJECT_ID"
export GOOGLE_CLOUD_LOCATION="global"
export GOOGLE_GENAI_USE_VERTEXAI=True
export GOOGLE_CLOUD_PROJECT="$PROJECT_ID"

# 4. Run headless CLI JSON inspection (JSON envelope on stdout, diagnostics on stderr)
agy -p "Summarize tracking_service.py in two sentences and name one legacy risk." \
  --output-format json | jq '{status, duration_seconds, num_turns, usage, response}'

# 5. Install and run the Antigravity Python SDK (read-only built-in tools)
uv add google-antigravity
uv run python sdk_check.py --project "$PROJECT_ID" --location global

# 6. Clear shell auth variables and verify clean state
unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_GENAI_USE_VERTEXAI
python3 -B -m unittest discover -v
./cleanup.sh --dry-run
```

## Cost & cleanup

- **Local unit tests & dry-run:** `$0.00`.
- **Live CLI + SDK checks:** Billed strictly per token against your Google Cloud project at Agent Platform rates (Gemini 4 Hydrogen `global`: `$1.50` / 1M input tokens, `$7.50` / 1M output tokens — both live checks consume only a few thousand tokens, well under `$0.02` total).
- **Idle cost:** **`$0.00/hr`** — this lesson provisions zero persistent cloud infrastructure. Run `./cleanup.sh --apply` to remove any local Python cache directories.

## Official documentation (verified 2026-11-25)

- Choose your Antigravity (Overview): https://antigravity.google/docs/overview/
- Get started (CLI, App, SDK, IDE extensions): https://antigravity.google/docs/getting-started/
- Authenticate (ADC & OAuth): https://antigravity.google/docs/install/
- Plans (Personal Google Accounts): https://antigravity.google/docs/plans/
- Pay As You Go (Google Cloud project): https://antigravity.google/docs/pay-as-you-go/
- Google Workspace accounts (3-option comparison): https://antigravity.google/docs/workspace/
- Enterprise (Gemini Enterprise, WIF, VPC-SC): https://antigravity.google/docs/enterprise/
- Antigravity CLI Headless Mode: https://antigravity.google/docs/cli/headless/
- Antigravity CLI Reference: https://antigravity.google/docs/cli/reference/
- Antigravity Python SDK Overview & Tools: https://antigravity.google/docs/sdk/overview/
- PyPI `google-antigravity`: https://pypi.org/project/google-antigravity/
- Model Garden / Agent Platform Pricing: https://cloud.google.com/model-garden/pricing
