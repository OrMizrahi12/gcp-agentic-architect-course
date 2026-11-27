# Lesson 10.2 — Lab Rehearsal 2: Debug a Broken Agent

Local `$0.00/hr` Part 2 timed debugging rehearsal workbench (`broken/` vs
`fixed/`), deterministic grader, live ADK `2.15.1` pytest suite, cleanup
script, and one-page playbook for **Lesson 10.2** of the *Google Cloud
Certified Professional Agentic Architect* course.

Every ADK `2.15.1` mechanic (`RunConfig.max_llm_calls`, `LoopAgent`
`max_iterations`, `App(plugins=[...])` vs deprecated `Runner(plugins=...)`,
`TrajectoryEvaluator` `ANY_ORDER`) and official Google Cloud IAM / VPC-SC
/ Cloud Trace / Cloud Run rule was verified live on **November 26, 2026**.

## Scenario (45-Minute Clock, `0/100 FAIL` -> `100/100 PASS`)

You inherit Kestrel Couriers' unfamiliar **Customs Escalation Agent**
(`kestrel_customs_escalation`) with three live release blockers:

1. **Bug 1 — Eval & Tool Contract (`35 pts`):** `lookup_customs_hold`
   returns raw string cents (`"4500"`) instead of float `amount_usd`
   (`45.0`), returns `{}` on unknown parcels instead of explicit
   `status: "NOT_FOUND"` + `error_code: "PARCEL_UNKNOWN"`, and
   `evals/test_config.json` locks `EXACT` instead of `ANY_ORDER`.
2. **Bug 2 — Runaway Loop & Plugins (`35 pts`):** `agent.py` sets
   `RunConfig(max_llm_calls=0)` (disables enforcement!), leaves
   `LoopAgent(max_iterations=None)` (infinite), relies on a 60-second
   duration alert (fires after spend), and wires deprecated
   `Runner(plugins=[])` instead of `App(plugins=[CustomsLoopBreakerPlugin])`
   + `Runner(app=app)`.
3. **Bug 3 — `403` IAM vs VPC-SC & Cloud Run (`30 pts`):** Logs show `403`
   with `vpc_sc_unique_id: null` (IAM, not VPC-SC) and dropped Cloud Trace
   spans. Fix missing `principal://` on `spec.effectiveIdentity`, apply
   two-step `secret_env` (create -> bind secret-level `secretAccessor`,
   `aiplatform.user`, `cloudtrace.agent` -> patch), and harden Cloud Run
   (`--no-allow-unauthenticated`, `--otel_to_cloud`,
   `--session_service_uri=agentengine://4096`).

## Files in This Kit

- [`lab2-brief.md`](lab2-brief.md) — Part 2 handoff brief and 45-min table.
- [`broken/`](broken/) — Runnable buggy agent (`0/100 FAIL`).
- [`fixed/`](fixed/) — Surgical layer-by-layer fixes (`100/100 PASS`).
- [`grade_lab2.py`](grade_lab2.py) — Grader CLI (`--target broken|fixed`,
  `--step triage|bug1|bug2|bug3|all`) with live ADK `2.15.1` evals.
- [`part2-debug-playbook-card.md`](part2-debug-playbook-card.md) —
  One-page Part 2 debugging playbook, default-role note, and 4 traps.
- [`test_lab2_rehearsal.py`](test_lab2_rehearsal.py) — 7-test suite
  covering broken `0/100`, fixed `100/100`, live `ANY_ORDER`, zero
  deprecation warnings on `App(plugins=[...])`, loop breaker, and
  `LlmCallsLimitExceededError`.
- [`cleanup.sh`](cleanup.sh) — Removes local caches (`$0.00/hr` verified).

## Quick Start (Local, `$0.00/hr`)

```bash
# 1. Read the brief and reproduce all 3 failing signatures (0/100 FAIL)
cat lab2-brief.md
python3 grade_lab2.py --target broken --step triage

# 2. Inspect surgical diffs layer by layer
diff -u broken/tools.py fixed/tools.py
diff -u broken/evals/test_config.json fixed/evals/test_config.json
diff -u broken/iam_and_deploy.json fixed/iam_and_deploy.json
./fixed/fix_iam.sh --dry-run

# 3. Verify each bug and run Full-Suite Re-Verification (100/100 PASS)
python3 grade_lab2.py --target fixed --step bug1
python3 grade_lab2.py --target fixed --step bug2
python3 grade_lab2.py --target fixed --step bug3
python3 grade_lab2.py --target fixed --step all

# 4. Run live ADK 2.15.1 grader and 7-test pytest suite (requires uv)
uv run --with "google-adk[eval]==2.15.1" \
  python grade_lab2.py --target fixed --step all
uv run --with "google-adk[eval]==2.15.1" --with pytest \
  pytest -v test_lab2_rehearsal.py

# Or run the stdlib unittest fallback with zero external packages
python3 -m unittest -v test_lab2_rehearsal.py

# 5. Clean local caches and confirm $0.00/hr idle cost
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Official Documentation (Verified 2026-11-26)

- ADK Evaluation & Criteria: https://adk.dev/evaluate/criteria/
- ADK Plugins (`App(plugins=...)`): https://adk.dev/plugins/
- ADK Function Tools: https://adk.dev/tools-custom/function-tools/
- ADK Deploy to Cloud Run: https://adk.dev/deploy/cloud-run/
- Cloud Run Troubleshooting:
  https://docs.cloud.google.com/run/docs/troubleshooting
- VPC Service Controls Troubleshooting:
  https://docs.cloud.google.com/vpc-service-controls/docs/troubleshooting
- Cloud Trace IAM (`roles/cloudtrace.agent`):
  https://docs.cloud.google.com/trace/docs/iam
- Gemini Enterprise Agent Platform Docs (`docs.cloud.google.com`):
  Agent Identity (`scale/runtime/agent-identity`) and Troubleshooting
  (`troubleshooting/agent-deployment`, `troubleshooting/agent-usage`).
