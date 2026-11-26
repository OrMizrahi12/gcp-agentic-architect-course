# Lesson 7.8 — Exam Drill: Evaluation

Module 7 capstone drill covering **Exam Guide Section 4.1** (*Evaluating agents in development and in production*, part of Section 4 ~22% weight): ADK evaluation (`*.test.json` vs `*.evalset.json`, `EXACT`/`IN_ORDER`/`ANY_ORDER`, `ROUGE-1` vs `final_response_match_v2`, dynamic `UserSimulator`), Gemini Enterprise Agent Platform Evals (**Gen AI Evals**) & calibrated Custom Autoraters (`types.LLMMetric`, `AutoraterConfig(flip_enabled=True)`, `temperature=0`, Cohen's kappa SME alignment), 2x2 RAG localization (zero-LLM `Recall@K`/`NDCG@K`, `CheckGrounding` `< 500 ms` / `GROUNDING` vs `PARAMETRIC_LEAK`), continuous CI gating (`agents-cli eval run --fail-under` exit `1`, `INFORMATIONAL` efficiency metrics, keyless GitHub Actions WIF), and production `OnlineEvaluator` monitors (10-minute async loop, OTel `EVENT_ONLY`, bounded `maxEvaluatedSamplesPerRun`, Cloud Monitoring `aiplatform.googleapis.com/online_evaluator/scores` rolling alerts, and P4SA least-privilege IAM). All API behaviors and flags are verified against official ADK `2.15.1`, Agents CLI `1.16.0`, and Google Cloud documentation (`2026-11-26`).

## Files in This Kit

- **`section4_1_drill.py`** — Self-contained Python 3 standard-library interactive terminal drill (zero cloud account or third-party packages required). Walks through **5 original Section 4.1 exam scenarios** (`Q1=C · Q2=A · Q3=D · Q4=B · Q5=A`) across 6 structured elimination stages (`READ` -> `CONSTRAINT` -> `ELIM 1..3/3` -> `VERIFIED`), plus the Evaluation Framework Selector, `5 / 5 VERIFIED` scorecard, and Five Named Traps recap.
- **`test_section4_1_drill.py`** — Standard-library `unittest` suite (`8/8` checks) verifying layout width/height (`<= 76x24`), balanced answer distribution, terminal cursor hide/restore safety, selector width, and CLI flags.
- **`eval-framework-selector.md`** — Printable and terminal-friendly (`<= 76` columns) Section 4.1 Evaluation Framework & Metric Decision Matrix, all five named Module 7 traps, and the full 5-question / 20-option elimination key.

## Running the Drill and Tests Locally

```bash
# Run the interactive terminal drill
# Keys: Enter/Space: next | b: back | m: matrix | 1-5: jump to Q | s: scorecard | t: traps | q: quit
python3 section4_1_drill.py

# Jump straight to one screen or run the layout self-check
python3 section4_1_drill.py --screen matrix
python3 section4_1_drill.py --check-layout

# Run the unit test suite (8/8 checks)
python3 -m unittest -v test_section4_1_drill.py

# Print the terminal-sized quick-reference tables
sed -n '11,31p' eval-framework-selector.md   # Evaluation Framework Selector
sed -n '33,55p' eval-framework-selector.md   # Metric & RAG Diagnostic Matrix
```

## Four Evaluation Framework Boundaries

1. **ADK Eval (`adk web` / `adk eval` / `pytest`):** Local inner-loop unit (`*.test.json`, 1 session) and multi-session integration suites (`*.evalset.json`). Configure `ANY_ORDER` for independent parallel tool calls and `final_response_match_v2` for paraphrased replies; remember reference metrics are unsupported with dynamic `UserSimulator` (`ConversationScenario`).
2. **CI Evaluation Gate (`agents-cli eval run --fail-under` + Keyless WIF):** Pass explicit `--fail-under METRIC=SCORE` or `thresholds:` so regressions exit `1` after saving JSON/HTML reports (omitting both prints `RESULT: NOT GATED` and exits `0`). Never place thresholds on always-on `INFORMATIONAL` efficiency metrics (`token_usage_v1`, `tool_call_count_v1`, `inference_call_count_v1`, `invocation_duration_v1` raise `ValueError`). Authenticate GitHub Actions with keyless Workload Identity Federation (`id-token: write`, numeric project number, repo `attribute_condition`), never static JSON service-account keys.
3. **Gen AI Eval Service & Custom Autoraters (`types.LLMMetric` + RAG 2x2):** Use managed rubrics (`GENERAL_QUALITY`, `TOOL_USE_QUALITY`, `GROUNDING`, `HALLUCINATION`, `SAFETY` where `safety_v3` scores `1=violated, 0=safe`) for standard quality, and calibrated Custom Autoraters (`LLMMetric` binary checklist, `AutoraterConfig(flip_enabled=True)`, `temperature=0`, Cohen's kappa `>= 0.6` against SME labels) for proprietary business rules. For RAG, separate zero-LLM IR (`Recall@K`, `NDCG@K`) and `CheckGrounding` (`< 500 ms`) / `GROUNDING` from `FINAL_RESPONSE_MATCH` so `RETRIEVAL_FIX` misses and `PARAMETRIC_LEAK` answers are caught immediately.
4. **Production Online Monitors (`OnlineEvaluator` + Cloud Monitoring + Custom IAM):** Runs asynchronously on a fixed 10-minute loop. Requires `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT="EVENT_ONLY"` + `OTEL_SEMCONV_STABILITY_OPT_IN="gen_ai_latest_experimental"` (otherwise spans emit `NO_CONTENT`). Bound spend with `randomSampling.percentage` and non-zero `maxEvaluatedSamplesPerRun` (`0` = unbounded), alert on `aiplatform.googleapis.com/online_evaluator/scores` across rolling multi-window durations, and isolate `aiplatform.onlineEvaluators.create` in a custom admin role while keeping application developers on `roles/aiplatform.viewer` (because `roles/aiplatform.user` grants project-wide P4SA monitor creation across any agent).
