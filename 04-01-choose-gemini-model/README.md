# Module 4 · Lesson 4.1 — Choose a Gemini model: tiers, thinking and context

Hands-on benchmark harness, explicit context caching demo, offline verification suite, Section 3.1 exam card, and teardown script for **Google Cloud Certified Professional Agentic Architect — Exam Guide Section 3.1**.

## Included Files

- `model-benchmark/compare_models.py` — Live 2-task (`triage` + 3-clause `$45.00` cold-chain `policy`) benchmark across `gemini-3.5-flash-lite`, `gemini-3.8-flash`, and `gemini-4-argon` with `ThinkingConfig(thinking_level=...)`, `--demo-budget-error` live HTTP 400 validation trap demo, `--dry-run` offline formatting/pricing check, and `--json-out` export.
- `model-benchmark/context_cache_demo.py` — Live explicit context caching demo (`client.caches.create`, `CreateCachedContentConfig`, `cached_content`, `client.caches.delete`) on a `>16,500`-token Kestrel Operations Handbook on `gemini-3.8-flash`, reporting cached hit rate, hourly storage cost, and break-even queries/hour. Supports `--keep-cache` and `--dry-run`.
- `model-benchmark/test_local_helpers.py` — 11 offline unit tests (zero external API calls) verifying output-billed thinking token math, `+10%` regional endpoint pricing, `90%` vs `95%` cache discounts, API trap validation, objective `$45.00` refund grading, terminal display width (`<= 76` chars), and `cleanup.sh`.
- `model-benchmark/model-selection-card.md` — Concise Exam Section 3.1 reference sheet (GA model matrix, context & caching comparison, SDK environment variables, and the 4 named Section 3.1 exam traps).
- `model-benchmark/cleanup.sh` — Deletes active explicit context caches created by `context_cache_demo.py` and confirms `$0.00/hr` idle cost (`--dry-run` supported).

## Quick Start (Offline Tests — $0.00)

Run all 11 unit tests and offline dry runs without touching Google Cloud:

```bash
cd model-benchmark
python3 -B -m unittest test_local_helpers.py -v
python3 -B compare_models.py --dry-run
python3 -B compare_models.py --demo-budget-error --dry-run
python3 -B context_cache_demo.py --dry-run
./cleanup.sh --dry-run
```

## Live Run on Google Cloud Agent Platform (< $0.02 total)

Requires a Google Cloud project with `aiplatform.googleapis.com` enabled, paid billing attached (accounts created or upgraded on/after November 16, 2026 cannot apply the `$300` Free Trial credit to Agent Platform / Gemini), Application Default Credentials (`gcloud auth application-default login`), and `google-genai` installed (`pip install google-genai`).

```bash
export GOOGLE_GENAI_USE_ENTERPRISE=True   # formerly GOOGLE_GENAI_USE_VERTEXAI=True
export GOOGLE_CLOUD_PROJECT="<your-project-id>"
export GOOGLE_CLOUD_LOCATION="global"

cd model-benchmark
python3 compare_models.py --demo-budget-error
python3 compare_models.py --json-out live-benchmark-results.json
python3 context_cache_demo.py --keep-cache --json-out live-cache-results.json
./cleanup.sh
```

Always run `./cleanup.sh` after `--keep-cache` to delete the explicit context cache and restore `$0.00/hr` idle cost.

## Four Named Section 3.1 Exam Traps

1. **Trap 1 — `thinking_budget` vs `thinking_level`:** Gemini 2.5 used `thinking_budget`; Gemini 3+ uses discrete `thinking_level` (`MINIMAL`/`LOW`/`MEDIUM`/`HIGH`/`XHIGH`). Passing `thinking_budget` to Gemini 4, or `MINIMAL` to `gemini-3.8-flash` or Gemini 4, throws HTTP `400 INVALID_ARGUMENT`.
2. **Trap 2 — Output-billed thinking tokens (`5x–8x` input):** `thoughts_token_count` bills at the output token rate. Route routine extraction/triage to `gemini-3.5-flash-lite` at `MINIMAL` (or `LOW`), reserve `gemini-3.8-flash` (`MEDIUM`) or `gemini-4-argon` (`HIGH`) for complex disputes, and raise `3.5-flash-lite` to `MEDIUM`/`HIGH` when used as an autonomous multi-step tool subagent.
3. **Trap 3 — Explicit cache idle storage waste & Gemini 4 mismatch:** Explicit caches charge hourly storage (`$1.00/1M tok-hr` Flash, `$4.50/1M` Pro) even when idle, so low-reuse prompts lose money versus `$0`-storage implicit caching. Gemini 4 models reject explicit caches because `95%`-off in-memory + durable implicit caching is enabled by default.
4. **Trap 4 — `global` endpoint vs regional residency/CMEK & retired 2.5 IDs:** `global` gives base rates and fewer `429` errors, whereas ML data residency (`us`/`eu`/single region), CMEK, tuning, and RAG corpora require regional endpoints (`+10%` inference). Never select retired `gemini-2.5-*` model IDs (retired October 20, 2026).
