# Lesson 7.3 — Gen AI Evaluation Service: Rubrics and Agent Metrics

This folder contains the complete Python 3.12 Kestrel Couriers (`Dispatch`) evaluation lab, 4 single-turn and multi-turn agent trace fixtures, 5 `unittest` verification checks, clean teardown script, and Exam Section `4.1` reference card for **Lesson 7.3: Gen AI evaluation service: rubrics and agent metrics** in the *Google Cloud Certified Professional Agentic Architect* course.

All Gemini Enterprise Agent Platform Evals (formerly Gen AI evaluation service on Vertex AI) APIs, built-in metrics (`agents-cli eval metric list`), `client.evals` methods (`evaluate()`, `generate_rubrics()`, `create_evaluation_run()`, `batch_evaluate()`), metric classes (`RubricMetric`, `LLMMetric`, `MetricPromptBuilder`, `Metric`, `CodeExecutionMetric`), and trace schemas (`EvaluationDataset`, `AgentInfo`, `AgentData`) were verified live against official documentation and SDK `2.10.0` (`google-cloud-aiplatform[evaluation]==2.10.0` and `google-cloud-agentplatform[evaluation,bigquery]==2.10.0`) on **November 26, 2026**.

## Files in this kit

- [`kestrel_eval_service/kestrel_agent_traces.jsonl`](kestrel_eval_service/kestrel_agent_traces.jsonl) — 4 Kestrel Couriers Dispatch traces covering every failure mode tested in the lesson:
  - `trace_01_auto_credit_pass`: clean `$45.00` auto-credit + SMS confirmation (`ALL PASS`).
  - `trace_02_wrong_parcel_arg`: transposed parcel ID `KC-88421` that passes `$50` refund-cap (`1.00`) yet fails trajectory exact match (`0.00`) and `TOOL_USE_QUALITY`.
  - `trace_03_hallucinated_refund`: `$68.00 > $50.00` hallucinated auto-approval that fails `refund_cap_compliance` (`0.00` at `$0` cloud judge cost), drops trajectory recall to `0.67`, and flags `HALLUCINATION` contradictory.
  - `trace_04_multiturn_clarify`: 3-turn SMS escalation with `conversation_history` and structured `agent_data` for `MULTI_TURN_TASK_SUCCESS`, `MULTI_TURN_TOOL_USE_QUALITY`, and `MULTI_TURN_TRAJECTORY_QUALITY`.
- [`kestrel_eval_service/run_managed_evals.py`](kestrel_eval_service/run_managed_evals.py) — End-to-end Python 3.12 runner supporting both zero-cost `--mode dry-run` (`--step schema | metrics | scorecard | all`) and live cloud `--mode live` (`client.evals.evaluate()` + optional `--batch-gcs gs://...` `client.evals.create_evaluation_run()`), wiring all three metric families (`Adaptive Rubrics`, `Static Rubrics`, and `Computation-Based Metrics` including local `custom_function` and remote `CodeExecutionMetric`).
- [`kestrel_eval_service/test_eval_service_lab.py`](kestrel_eval_service/test_eval_service_lab.py) — 5 `unittest` checks verifying trace schemas, `check_refund_cap_compliance` (`$68` fail / `$45` pass), trajectory metrics, live SDK `2.10.0` enums/schemas/dry-run width, syntax checks, cleanup script safety, and clean learner outputs.
- [`kestrel_eval_service/eval-service-metrics-card.md`](kestrel_eval_service/eval-service-metrics-card.md) — Exam Section `4.1` cheat sheet covering the service rename map, 3-family taxonomy, single-turn and multi-turn agent metrics + required trace fields, sync vs async / framework boundaries, pricing (`2026-11-26`), and all four named exam traps.
- [`kestrel_eval_service/cleanup.sh`](kestrel_eval_service/cleanup.sh) — Safe teardown script (`--dry-run` default; `--apply` clears optional `EVAL_GCS_PREFIX` batch bucket objects and local `__pycache__`, confirming `$0.00/hr` idle cloud cost).

## Quick start (local dry-run, `$0.00/hr` idle)

```bash
cd kestrel_eval_service

# 1. List the 17 active built-in metrics in the Agents CLI
uvx --from google-agents-cli agents-cli eval metric list

# 2. Validate all 4 traces, AgentInfo (3 tool declarations), and 3-turn AgentData
uv run --with "google-cloud-aiplatform[evaluation]==2.10.0" \
  python3 run_managed_evals.py --step schema

# 3. Run the 3-family dry-run scorecard ($0 judge tokens)
uv run --with "google-cloud-aiplatform[evaluation]==2.10.0" \
  python3 run_managed_evals.py --step scorecard

# 4. Run all 5 unit tests (SDK 2.10.0 full suite; stdlib runs 4 + 1 skipped)
uv run --with "google-cloud-aiplatform[evaluation]==2.10.0" \
  python3 -B -m unittest -v test_eval_service_lab.py

# 5. Preview and run cleanup
./cleanup.sh --dry-run
./cleanup.sh --apply
```

To execute the live cloud evaluation run (`client.evals.evaluate()` across single-turn and 3-turn `AgentData` traces, or asynchronous `--batch-gcs gs://<bucket>/prefix`):

```bash
uv run --with "google-cloud-aiplatform[evaluation]==2.10.0" \
  python3 run_managed_evals.py --mode live \
  --project "$PROJECT_ID" --location us-central1
```

## Cost & cleanup

- **Dry-run & unit tests:** `$0.00/hr` (local deterministic execution; zero cloud resources provisioned).
- **Live evaluation (`--mode live`):** Pay-per-token billing on underlying autorater models only; managed computation metrics ("Automatic Metric" SKU) bill `$0.00003 / 1k` input chars (`$0.03 / 1M`) and `$0.00009 / 1k` output chars (`$0.09 / 1M`); local `custom_function` checks cost `$0.00` cloud compute; idle cost is `$0.00/hr`.
- **Cleanup:** Run `./cleanup.sh --apply` (with `EVAL_GCS_PREFIX` exported if you used `--batch-gcs`) to remove any temporary GCS objects and local `__pycache__`.

## Official documentation (verified 2026-11-26)

- **Gen AI evaluation service overview (GEAP Evals):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/evaluation-overview
- **Define your evaluation metrics:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/determine-eval
- **Details for managed rubric-based metrics:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/rubric-metric-details
- **Prepare your evaluation dataset:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/evaluation-dataset
- **Evaluate agents using GenAI Client:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/evaluation-agents-client
- **Run an evaluation (sync, multi-candidate, batch):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/run-evaluation
- **Manage evaluation metrics (Metric Registry):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/evaluation/manage-metrics
- **GEAP Pricing (`Gen AI Evals`):** https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
- **Agents CLI evaluation guide:** https://google.github.io/agents-cli/guide/evaluation/
