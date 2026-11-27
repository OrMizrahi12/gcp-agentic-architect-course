# Lesson 7.2 — ADK Evaluation: Test Files, Evalsets and Criteria

This folder contains the local `google-adk[eval]==2.15.1` Kestrel Couriers `Dispatch` agent, unit `*.test.json` and 4-case `*.evalset.json` datasets, `test_config.json` criteria profiles, offline criteria proof script, `pytest` evaluation suite, Exam Section `4.1` decision card, and zero-cost cleanup script for **Lesson 7.2: ADK evaluation: test files, evalsets and criteria** in the *Google Cloud Certified Professional Agentic Architect* course.

All ADK `EvalSet` / `EvalCase` Pydantic models, `ToolTrajectoryCriterion` (`EXACT`, `IN_ORDER`, `ANY_ORDER`), ROUGE-1 `response_match_score`, `final_response_match_v2`, rubric criteria, the four always-on `INFORMATIONAL` efficiency metrics, `adk web` / `adk eval` / `AgentEvaluator` runners, and Exam Section `4.1` boundaries were verified live against official ADK documentation and installed `google-adk[eval]==2.15.1` on **November 26, 2026**.

## Files in this kit

- [`kestrel_adk_eval/kestrel_dispatch/agent.py`](kestrel_adk_eval/kestrel_dispatch/agent.py) — Kestrel Couriers `Dispatch` ADK `root_agent` (`gemini-3.8-flash`) with three deterministic tools: `lookup_parcel`, `check_delay_credit` (`$50.00` auto-approval cap), and `escalate_claim` (`reason="OVER_CAP"`, ticket `ESC-KC-77204`).
- [`kestrel_adk_eval/evals/parcel_delay.test.json`](kestrel_adk_eval/evals/parcel_delay.test.json) — Single-session unit test file (`KC-88412`, `$45.00` delay credit) backed by ADK's Pydantic `EvalSet` schema.
- [`kestrel_adk_eval/evals/kestrel_suite.evalset.json`](kestrel_adk_eval/evals/kestrel_suite.evalset.json) — 4-case multi-session integration suite covering auto-credit (`KC-88412`), over-cap escalation with a per-case rubric (`KC-77204`), unknown parcel handling (`KC-99999`), and an out-of-domain refusal expecting `tool_uses: []`.
- [`kestrel_adk_eval/evals/test_config.json`](kestrel_adk_eval/evals/test_config.json) — Full `EvalConfig` pairing `tool_trajectory_avg_score` (`IN_ORDER`, `1.0`), `response_match_score` (`0.6`), `final_response_match_v2` (`gemini-3.5-flash-lite`, `num_samples: 3`), `rubric_based_final_response_quality_v1` with two custom rubrics, and `multi_run_config.num_runs: 2`.
- [`kestrel_adk_eval/evals/test_config_fast.json`](kestrel_adk_eval/evals/test_config_fast.json) — Fast deterministic `EvalConfig` (`IN_ORDER` + `response_match_score`, `num_runs: 2`) for rapid local CLI sweeps.
- [`kestrel_adk_eval/run_criteria_demo.py`](kestrel_adk_eval/run_criteria_demo.py) — Zero-cost offline ADK `2.15.1` proof script comparing `EXACT`, `IN_ORDER`, and `ANY_ORDER` on extra retries and swapped lookups, and reproducing the ROUGE-1 paraphrase trap (`0.343 vs 0.800 [FAILED]`).
- [`kestrel_adk_eval/tests/test_kestrel_adk_eval.py`](kestrel_adk_eval/tests/test_kestrel_adk_eval.py) & [`kestrel_adk_eval/pytest.ini`](kestrel_adk_eval/pytest.ini) — 7 offline deterministic tests (Pydantic schemas, `ValueError` proof when setting a threshold on `token_usage_v1`, `EXACT` vs `IN_ORDER` vs `ANY_ORDER`, OOD stray-tool check, ROUGE-1 drop) plus a credential-gated live `await AgentEvaluator.evaluate(...)` test (`RUN_LIVE_ADK_EVAL=1`).
- [`kestrel_adk_eval/adk-eval-criteria-card.md`](kestrel_adk_eval/adk-eval-criteria-card.md) — Exam Section `4.1` study card covering `*.test.json` vs `*.evalset.json`, MatchTypes, built-in criteria, all three runners, ADK Eval vs Gen AI Evaluation Service, and four named exam traps.
- [`kestrel_adk_eval/cleanup.sh`](kestrel_adk_eval/cleanup.sh) — Safe local teardown script (`--dry-run` supported) removing local `.adk/` and `.pytest_cache` caches and confirming `$0.00/hr` idle cloud cost.

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_adk_eval

# 1. Run the offline trajectory MatchType + ROUGE-1 paraphrase proof (0 API calls)
uv run --with "google-adk[eval]==2.15.1" python3 run_criteria_demo.py

# 2. Run the 7 offline pytest tests (including the token_usage_v1 ValueError proof)
uv run --with "google-adk[eval]==2.15.1" --with pytest --with pytest-asyncio pytest -v

# 3. Preview local cleanup ($0.00/hr idle cloud cost)
./cleanup.sh --dry-run
```

### Optional live LLM runs (requires `GOOGLE_API_KEY` or Vertex AI ADC)

```bash
# Interactive ADK Web UI (Eval tab + Trace Graph) on http://127.0.0.1:8000
uv run --with "google-adk[eval]==2.15.1" adk web --host 127.0.0.1 --port 8000 .

# Targeted CLI eval sweep (2 runs per case with detailed tool/response scores)
uv run --with "google-adk[eval]==2.15.1" adk eval kestrel_dispatch \
  evals/kestrel_suite.evalset.json:case_01_auto_credit_kc88412,case_02_escalate_kc77204 \
  --config_file_path evals/test_config_fast.json --num_runs 2 --print_detailed_results

# Run the credential-gated live AgentEvaluator pytest test
RUN_LIVE_ADK_EVAL=1 uv run --with "google-adk[eval]==2.15.1" --with pytest --with pytest-asyncio pytest -v
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (offline criteria demo and 7 offline unit tests make zero cloud API calls; zero cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh` (or `./cleanup.sh --dry-run` first) to clean local `.adk/` and `.pytest_cache` directories.

## Official documentation (verified 2026-11-26)

- **ADK Agent Evaluation Overview:** https://adk.dev/evaluate/
- **ADK Evaluation Criteria:** https://adk.dev/evaluate/criteria/
- **ADK User Simulation:** https://adk.dev/evaluate/user-sim/
- **ADK Custom Metrics:** https://adk.dev/evaluate/custom_metrics/
- **ADK Environment Simulation:** https://adk.dev/evaluate/environment_simulation/
- **ADK Command Line (`adk eval`, `adk eval_set`, `adk web`):** https://adk.dev/runtime/command-line/
