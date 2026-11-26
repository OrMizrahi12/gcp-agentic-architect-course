# Lesson 8.8 — Troubleshoot Drift and Hallucinations

This folder contains the standalone local Python `3.12+` stdlib troubleshooting workbench, 18 failing Kestrel Dispatch evaluation traces plus 12 golden regression baseline cases, automated unit tests (including live `google-cloud-agentplatform==2.10.0` SDK signature checks), Exam Section `4.2` decision card, and `$0.00/hr` cleanup script for **Lesson 8.8: Troubleshoot drift and hallucinations** in the *Google Cloud Certified Professional Agentic Architect* course.

All Gemini Enterprise Agent Platform Automatic Loss Analysis APIs (`client.evals.generate_loss_clusters`, `global` region only), static rubric metrics (`hallucination_v2`, `grounding_v2`, deprecated `GROUNDEDNESS`), ADK local `hallucinations_v1` and Function Tool return contracts, Discovery Engine `CheckGrounding`, RAG Engine `RagDataSchema`/`RagMetadata` (`v1beta1`, non-serverless), Memory Bank TTL/revision rollbacks, and GA model lifecycle dates (`gemini-3.8-flash` 12-month stability, `gemini-4-neon` 45-day short-term notice) were verified live against official documentation and `google-cloud-agentplatform==2.10.0` on **November 26, 2026**.

## Files in this kit

- [`kestrel_drift_debug/eval_failures_sample.json`](kestrel_drift_debug/eval_failures_sample.json) — 18 failing Kestrel Dispatch evaluation traces across 3 systemic production clusters (`9` Tool Schema / Unit Drift, `6` Missing Abstention on Empty Tool `{}`, `3` Stale `2025` `$30` vs `2026` `$50` Corpus Policy Drift) plus 12 existing golden baseline regression cases.
- [`kestrel_drift_debug/drift_debugger.py`](kestrel_drift_debug/drift_debugger.py) — Python `3.12+` stdlib CLI (`--step cluster | trace | fix | verify | all`) demonstrating:
  - **Step 1 (`--step cluster`):** Ranks all 18 failures into 3 semantic clusters (`9 + 6 + 3 = 18`, 100% coverage) mapped to Agent Platform Automatic Loss Analysis taxonomies (`Tool Output Handling / Incorrect Tool Output Processing`, `Hallucination / Hallucination of Missing Information`, `Tool Response / Irrelevant Tool Response`);
  - **Step 2 (`--step trace`):** Attributes each flagship trace (`tr-c1-01`, `tr-c2-01`, `tr-c3-01`) to its exact `execute_tool -> call_llm` OpenTelemetry span;
  - **Step 3 (`--step fix`):** Applies layer-accurate fixes (`get_carrier_credit_fixed` cents-to-USD normalization + docstring, `lookup_parcel_fixed` structured `NOT_FOUND`/`PARCEL_UNKNOWN` + `AFTER_SYSTEM_INSTRUCTION` abstention rule, `search_policy_corpus_fixed` `policy_year==2026 AND status=='active'` filter + pinned `gemini-3.8-flash`);
  - **Step 4 (`--step verify`):** Proves `0/18 -> 18/18` drift passes, `12/12 -> 12/12` existing golden preservation (`0` regressions), prompt-hack regression proof on valid `$120` claims, and `30/30` promoted CI golden gate (`$0.00/hr` idle).
- [`kestrel_drift_debug/test_drift_debug_lab.py`](kestrel_drift_debug/test_drift_debug_lab.py) — 7 automated unit tests verifying cluster counts & taxonomies, span-level attribution, `0/18 -> 18/18` fixes & `0` golden regressions (plus prompt-only hack failure proof), 76-column CLI/card widths, syntax & cleanup script checks, zero leaks, and live `google-cloud-agentplatform==2.10.0` `Evals.generate_loss_clusters` (`global` region) & `hallucination_v2`/`grounding_v2` signature checks.
- [`kestrel_drift_debug/drift-hallucination-card.md`](kestrel_drift_debug/drift-hallucination-card.md) — Exam Section `4.2` study card mapping Root Cause → Cluster & Trace Signal → Exact Fix Layer → Verification Gate, verified 2026 evaluator specs, and four named Exam Section `4.2` traps.
- [`kestrel_drift_debug/cleanup.sh`](kestrel_drift_debug/cleanup.sh) — Safe teardown script (`--dry-run` default or `--apply`) clearing `./out`, `./__pycache__`, and `./.pytest_cache` and verifying `$0.00/hr` idle cost.

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_drift_debug

# 1. Step 1 — Group 18 failed traces into 3 ranked systemic clusters (9 + 6 + 3)
python3 drift_debugger.py --step cluster

# 2. Step 2 — Inspect exact execute_tool -> call_llm spans for each cluster
python3 drift_debugger.py --step trace

# 3. Step 3 — Review layer-accurate fixes (tool schema, abstention, RAG metadata, GA pin)
python3 drift_debugger.py --step fix

# 4. Step 4 — Verify BEFORE (0/18) vs AFTER (18/18) + 12/12 golden (0 regressions = 30/30 CI gate)
python3 drift_debugger.py --step verify

# 5. Run all 7 tests against live google-cloud-agentplatform==2.10.0 (or stdlib unittest offline)
uv run --with "google-cloud-agentplatform[evaluation,bigquery]==2.10.0" --with pytest pytest -v test_drift_debug_lab.py
# Offline stdlib alternative (6 pass, 1 optional SDK check skipped):
python3 -m unittest -v test_drift_debug_lab.py

# 6. Preview or apply local cleanup ($0.00/hr verified)
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (100% standalone local Python workbench; zero Google Cloud endpoints, monitors, or indexes provisioned).
- **Cleanup:** Run `./cleanup.sh --dry-run` to preview or `./cleanup.sh --apply` to clear `./out` and Python/pytest cache directories and confirm `$0.00/hr` idle cost.

## Official documentation (verified 2026-11-26)

- **Gemini Enterprise Agent Platform — View Evaluation Results & Automatic Loss Analysis:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/evaluation/view-results
- **Gemini Enterprise Agent Platform — Rubric Metric Details:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/rubric-metric-details
- **Agent Development Kit (ADK) — Evaluation Criteria:** https://adk.dev/evaluate/criteria/
- **Discovery Engine — `CheckGrounding` API:** https://docs.cloud.google.com/generative-ai-app-builder/docs/check-grounding
- **Gemini Enterprise Agent Platform — Model Versions & Lifecycle:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/model-versions
- **Agent Development Kit (ADK) — Function Tools:** https://adk.dev/tools-custom/function-tools/
- **Gemini Enterprise Agent Platform — RAG Engine Metadata Search:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/use-metadata-search
- **Gemini Enterprise Agent Platform — Memory Bank Revisions & TTL:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/revisions
- **Gemini Enterprise Agent Platform — Runtime Tracing & OpenTelemetry:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/tracing
