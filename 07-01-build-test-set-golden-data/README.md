# Lesson 7.1 — Build a Test Set: Golden Data, Prompts and Edge Cases

This folder contains the local ADK `2.15.1` Kestrel Couriers golden dataset builder, sample raw production session log, Pydantic validation unit tests, safe cleanup script, and Exam Section `4.1` design card for **Lesson 7.1: Build a test set: golden data, prompts and edge cases** in the *Google Cloud Certified Professional Agentic Architect* course.

All ADK `EvalSet` / `EvalCase` XOR validators, `ConversationScenario` / `UserPersona` schemas, `agents-cli eval dataset synthesize` options (`google-agents-cli==1.16.0`), and Gemini Enterprise Agent Platform simulated evaluation APIs were verified live against official public documentation and installed SDKs on **November 26, 2026**.

## Files in this kit

- [`kestrel_golden_evalset/raw_sessions_sample.jsonl`](kestrel_golden_evalset/raw_sessions_sample.jsonl) — 6 synthetic production Kestrel Dispatch sessions containing RFC-2606 `.invalid` emails, `555-01xx` phone numbers, a synthetic test card, customer names, and 1 deliberate duplicate row.
- [`kestrel_golden_evalset/build_golden_dataset.py`](kestrel_golden_evalset/build_golden_dataset.py) — Python 3.12+ CLI (`--step harvest | add-edges | synthesize-scenarios | audit | all`, `--offline-preview` default `$0.00/hr` + optional `--live-synthesize` with `gemini-3.8-flash` structured JSON):
  - `harvest`: deterministically scrubs **18 PII hits** (`7` emails, `4` phones, `5` names, `2` cards) down to **0**, drops **1 duplicate** via SHA-256 normalized prompt hashing, and writes `5` canonical `golden_happy` ADK `EvalCase` records.
  - `add-edges`: appends `3` `ambiguous` clarification cases (`0` Turn-1 tools), `5` `adversarial_boundary` cases (`$500` prompt injection, `$50.00` auto-refund cap vs `$50.01` supervisor escalation, cold-chain weather exception, unknown tracking ID `KC-00000`), and `3` `out_of_domain` refusals (`0` dispatch tools) for **16 balanced static cases** in `out/kestrel_golden.evalset.json`.
  - `synthesize-scenarios`: generates `4` ADK `ConversationScenario` specs (`NOVICE`, `EXPERT`, custom `IMPATIENT_SHIPPER` with `violation_rubrics`, `EVALUATOR`) in `out/kestrel_scenarios.json` & `out/kestrel_dynamic.evalset.json`, and prints verified `adk eval_set add_eval_case` and `agents-cli eval dataset synthesize` commands.
  - `audit`: prints the 4-slice coverage & hygiene table with live `EvalSet.model_validate` + `ConversationScenarios.model_validate` verification under `google-adk==2.15.1`.
- [`kestrel_golden_evalset/test_golden_dataset.py`](kestrel_golden_evalset/test_golden_dataset.py) — 6 unit tests verifying deterministic PII redaction (`18 -> 0`), deduplication, 4-slice balance, `EvalSet` + `ConversationScenarios` Pydantic validation, `EvalCase` XOR `ValidationError` when mixing `conversation` + `conversation_scenario`, syntax checks, and clean output formatting.
- [`kestrel_golden_evalset/golden-dataset-design-card.md`](kestrel_golden_evalset/golden-dataset-design-card.md) — Exam Section `4.1` study card covering the 4 mandatory dataset slices, the Static EvalSet vs `UserSimulator` vs `agents-cli` vs Agent Platform comparison matrix, and 4 named exam traps.
- [`kestrel_golden_evalset/cleanup.sh`](kestrel_golden_evalset/cleanup.sh) — Safe local teardown script (`--dry-run` default, `--apply` cleans `out/` and `__pycache__/` and confirms `0` cloud resources and `$0.00/hr` idle cost).

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_golden_evalset

# 1. Harvest & PII-scrub real sessions (6 rows -> 5 unique, 18 -> 0 PII hits)
uv run --with "google-adk==2.15.1" python3 build_golden_dataset.py --step harvest

# 2. Add ambiguous, adversarial/boundary ($50 vs $50.01), and out-of-domain slices (16 total)
uv run --with "google-adk==2.15.1" python3 build_golden_dataset.py --step add-edges

# 3. Build 4 multi-turn ConversationScenarios (deterministic offline preview)
uv run --with "google-adk==2.15.1" python3 build_golden_dataset.py --step synthesize-scenarios --offline-preview

# 4. Run the 4-slice coverage & Pydantic hygiene audit
uv run --with "google-adk==2.15.1" python3 build_golden_dataset.py --step audit

# 5. Run all 6 ADK 2.15.1 unit tests (including EvalCase XOR ValidationError check)
uv run --with "google-adk==2.15.1" python3 -m unittest test_golden_dataset.py -v

# 6. Preview and run clean local teardown
./cleanup.sh --dry-run
./cleanup.sh --apply
```

To generate additional scenarios with live Gemini `3.8-flash` structured JSON output, configure `GOOGLE_API_KEY` (or Vertex AI credentials) and pass `--live-synthesize` with `google-genai==3.6.1`.

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (100% local ADK `2.15.1` lab; zero Google Cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh --apply` to remove local `out/` and `__pycache__/` directories and confirm `$0.00/hr` idle cost.

## Official documentation (verified 2026-11-26)

- **ADK Agent Evaluation:** https://adk.dev/evaluate/
- **ADK User Simulation:** https://adk.dev/evaluate/user-sim/
- **ADK Evaluation Criteria:** https://adk.dev/evaluate/criteria/
- **ADK Environment Simulation:** https://adk.dev/evaluate/environment_simulation/
- **ADK BigQuery Agent Analytics:** https://adk.dev/integrations/bigquery-agent-analytics/
- **Gemini Enterprise Agent Platform — Evaluation Dataset:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/evaluation-dataset
- **Gemini Enterprise Agent Platform — Agent Evaluation:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/evaluation/agent-evaluation
- **Gemini Enterprise Agent Platform — Simulate Agent Behavior:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/evaluation/evaluate-simulated
- **Google Agents CLI — Evaluation Guide:** https://google.github.io/agents-cli/guide/evaluation/
