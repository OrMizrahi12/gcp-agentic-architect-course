# Lesson 7.4 — Custom Autoraters

This folder contains the local Python 3.12 Kestrel Couriers custom autorater calibration lab, baseline and anchored rubric prompts, 12-case SME human calibration dataset, 8 stdlib unit tests, safe cleanup script, and Exam Section `4.1` playbook card for **Lesson 7.4: Custom autoraters** in the *Google Cloud Certified Professional Agentic Architect* course.

All Gemini Enterprise Agent Platform evaluation APIs (`types.LLMMetric`, `types.MetricPromptBuilder`, `types.CodeExecutionMetric`, `AutoraterConfig(flip_enabled=True, sampling_count=...)`, `evaluate_autorater`, AutoSxS Cohen's kappa alignment) and ADK `EvalConfig.custom_metrics` were verified live against official public documentation and installed SDKs (`google-genai==3.6.1`, `google-cloud-aiplatform[evaluation]==2.10.0`) on **November 26, 2026**.

## Files in this kit

- [`kestrel_custom_autorater/human_calibration_set.jsonl`](kestrel_custom_autorater/human_calibration_set.jsonl) — 12 SME-labeled Kestrel Couriers claims support calibration cases (`6 PASS`, `6 FAIL`), including verbose `$68.00` cap violations (`CAL-01`), `$50.01` boundary breaches (`CAL-02`), verbose SMS breaches (`CAL-03`), terse compliant replies (`CAL-08`), `$50.00` exact-cap passes (`CAL-09`), and negated-channel edge cases (`CAL-12`).
- [`kestrel_custom_autorater/rubric_v1_vague.txt`](kestrel_custom_autorater/rubric_v1_vague.txt) — Anti-pattern baseline prompt (vague 1–5 Likert scale, score-first, zero boundary few-shots, no length-neutrality guard).
- [`kestrel_custom_autorater/rubric_v2_anchored.txt`](kestrel_custom_autorater/rubric_v2_anchored.txt) — Anchored 3-rule binary Pass/Fail rubric (`REFUND_CAP_50`, `TRACKING_AND_CODE`, `CHANNEL_SMS_ONLY`), explicit length neutrality, 3 boundary few-shots (`$68.00`, `$50.01`, `$50.00`), and evidence-first JSON schema.
- [`kestrel_custom_autorater/autorater_lab.py`](kestrel_custom_autorater/autorater_lab.py) — Self-contained CLI (`--step compare-rubrics | pairwise-flip | calibrate | all`, `--offline-calibration` zero-cost deterministic mode + optional `--live` mode via `google-genai==3.6.1` with `temperature=0.0`, `response_schema`, and majority voting):
  - `compare-rubrics`: contrasts `v1_vague` vs `v2_anchored` across trap cases `CAL-01`, `CAL-02`, `CAL-03`, and `CAL-08`.
  - `pairwise-flip`: demonstrates `AutoraterConfig(flip_enabled=True)` neutralizing Slot-1 position bias (`PAIR-2 KC-44105 | FIRST | FIRST | TIE`) and 5-sample majority voting (`FAIL` 80% agreement).
  - `calibrate`: computes Cohen's kappa (`0.333 BLOCK -> 0.833 READY`), balanced accuracy (`91.7%`), violation recall (`100%`), F1 (`0.923`), `2x2` confusion matrices, `CAL-12` false-positive diagnosis, Spearman's rho (`0.495`), and the `90%` raw-accuracy / `0.000` kappa imbalanced trap.
- [`kestrel_custom_autorater/test_autorater_lab.py`](kestrel_custom_autorater/test_autorater_lab.py) — 8 stdlib `unittest` checks covering Cohen's kappa, the `90%` imbalanced raw-accuracy trap, Spearman's rho with ties, pairwise flip neutralization and majority voting, the `v1 -> v2` calibration jump, rubric contrast, CLI width formatting, syntax checks, and zero leaks.
- [`kestrel_custom_autorater/custom-autorater-playbook-card.md`](kestrel_custom_autorater/custom-autorater-playbook-card.md) — Exam Section `4.1` study card covering metric tier selection, low-variance rubric anatomy, the 4 judge bias and variance controls table, meta-evaluation thresholds, and 4 named exam traps.
- [`kestrel_custom_autorater/cleanup.sh`](kestrel_custom_autorater/cleanup.sh) — Safe local teardown script (`--dry-run` default, `--apply` removes local `__pycache__` / `.pytest_cache` and confirms `0` cloud resources and `$0.00/hr` idle cost).

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_custom_autorater

# 1. Inspect v1 anti-pattern vs v2 anchored binary rubric
cat rubric_v1_vague.txt
cat rubric_v2_anchored.txt

# 2. Compare v1 vs v2 on verbosity and boundary traps (deterministic offline mode)
python3 autorater_lab.py --step compare-rubrics --offline-calibration

# 3. Demonstrate response flipping (Slot-1 bias -> TIE) and 5-sample majority voting
python3 autorater_lab.py --step pairwise-flip --offline-calibration

# 4. Run full human SME calibration (Cohen's kappa, 2x2 confusion matrices, 90% trap)
python3 autorater_lab.py --step calibrate --offline-calibration

# 5. Run all 8 stdlib unit tests
python3 -m unittest -v test_autorater_lab.py

# 6. Preview and run clean local teardown
./cleanup.sh --dry-run
./cleanup.sh --apply
```

To execute live judge calls against Gemini with structured JSON output and majority voting, configure `GOOGLE_API_KEY` (or Vertex AI credentials) and run:

```bash
uv run --with "google-genai==3.6.1" python3 autorater_lab.py \
  --step calibrate --live --judge-model gemini-4-argon --samples 3
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (100% Python 3.12 stdlib offline mode; zero Google Cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh --apply` to remove local `__pycache__` / `.pytest_cache` directories and confirm `$0.00/hr` idle cost.

## Official documentation (verified 2026-11-26)

- **Manage Evaluation Metrics (`LLMMetric`, `CodeExecutionMetric`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/evaluation/manage-metrics
- **Define Your Evaluation Metrics (`MetricPromptBuilder`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/determine-eval
- **Metric Prompt Templates:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/metrics-templates
- **Configure a Judge Model (`AutoraterConfig`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/configure-judge-model
- **Evaluate a Judge Model (`evaluate_autorater`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/evaluate-judge-model
- **AutoSxS Pairwise Evaluation & Cohen's Kappa:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/side-by-side-eval
- **ADK Custom Metrics:** https://adk.dev/evaluate/custom_metrics/
