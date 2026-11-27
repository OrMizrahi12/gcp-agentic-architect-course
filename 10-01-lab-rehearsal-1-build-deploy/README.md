# Lesson 10.1 — Lab Rehearsal 1: Build & Deploy Against the Clock

Timed Part 2 build-and-deploy rehearsal workbench for **Lesson 10.1** in
the *Google Cloud Certified Professional Agentic Architect* course.

Verified live on **November 26, 2026** against `google-adk[eval]==2.15.1`
and `google-agents-cli==1.16.0`: `SequentialAgent`, `LlmAgent`,
`FunctionTool(..., require_confirmation=...)`, `App(plugins=[...],
resumability_config=ResumabilityConfig(is_resumable=True))`,
`RunConfig(max_llm_calls=8)`, `ANY_ORDER` `EvalSet`, `AGENT_IDENTITY`,
`min_instances=0`, `max_instances=5`, `GOOGLE_GENAI_USE_ENTERPRISE=TRUE`,
`agents-cli deploy`, and `adk deploy agent_engine` (no `--staging_bucket`).

## Files in this kit

- `lab1-brief.md` — 45-minute written brief (`R1`-`R6`, `100` points) and
  5-window time-boxing plan (`0-5`, `5-20`, `20-30`, `30-40`, `40-45`).
- `starter/kestrel_triage/` — Clean learner skeleton (`# TODO` markers for
  `R1`-`R6`; `0/6 REQUIREMENTS PASS -- 0/100 FAIL` baseline).
- `solution/kestrel_triage/` — Complete ADK `2.15.1` reference solution
  (`tools.py`, `plugins.py`, `agent.py`, `__init__.py`,
  `.agent_engine_config.json`, `requirements.txt`, `evals/`, `deploy.sh`,
  `cleanup.sh`) passing `6/6 REQUIREMENTS PASS -- 100/100 PASS`.
- `grade_lab1.py` — Deterministic automated grader (`--target
  starter|solution`, `--step all|r1..r6`, `--json`, `--allow-fail`).
- `test_lab1_rehearsal.py` & `pytest.ini` — 7 unit and live ADK `2.15.1`
  tests with zero deprecation warnings.
- `part2-build-checklist-card.md` — Printable 45-minute time-box table,
  requirement audit grid, 4 exam-clock mistakes, and teardown rule.

## Quick start (local, $0.00/hr)

```bash
# 1. Read the 45-minute written brief before coding (Minutes 0-5)
cat lab1-brief.md

# 2. Check the failing starter baseline (0/100 FAIL)
python3 grade_lab1.py --target starter --allow-fail

# 3. Run all 7 tests with live ADK 2.15.1 (or bare stdlib unittest)
uv run --with "google-adk[eval]==2.15.1" --with pytest pytest -v
python3 -m unittest -v test_lab1_rehearsal.py

# 4. Preview deploy flags & run the local R6 smoke check ($0.00)
./solution/kestrel_triage/deploy.sh --method agents-cli --dry-run

# 5. Grade the reference solution (6/6 PASS -- 100/100 PASS)
uv run --with "google-adk[eval]==2.15.1" python3 grade_lab1.py \
  --target solution

# 6. Review the printable checklist card & $0.00/hr cleanup dry-run
cat part2-build-checklist-card.md
./solution/kestrel_triage/cleanup.sh --dry-run
```

## Cost & cleanup

- **Local rehearsal:** `$0.00/hr` (zero cloud resources provisioned).
- **Own Google Cloud project (optional live deploy):** Run
  `./solution/kestrel_triage/cleanup.sh --apply` when done to return to
  `$0.00/hr` idle spend.
- **Real Google Skills Part 2 exam lab:** NEVER delete your deployed
  runtime before the automated lab grader finishes scoring your work.

## Official documentation (verified 2026-11-26)

- ADK Sequential Agents:
  https://adk.dev/agents/workflow-agents/sequential-agents/index.md
- ADK Tool Confirmation (HITL):
  https://adk.dev/tools-custom/confirmation/index.md
- ADK Runtime Resume:
  https://adk.dev/runtime/resume/index.md
- ADK Plugins:
  https://adk.dev/plugins/index.md
- ADK Evaluation Criteria:
  https://adk.dev/evaluate/criteria/index.md
- Google Agents CLI Deployment:
  https://google.github.io/agents-cli/guide/deployment/
- Agent Runtime Deploy Guide:
  https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale
- Google Cloud Certification Exam FAQ (Part 2):
  https://support.google.com/cloud-certification/answer/18080541
