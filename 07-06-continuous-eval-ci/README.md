# Lesson 7.6 — A Continuous Evaluation Pipeline in CI

This folder contains the local CI evaluation lab, Cloud Build & GitHub Actions Workload Identity Federation (WIF) pipeline templates, ADK `2.15.1` `TrajectoryEvaluator` PR gate runner, deterministic Stage 1 `pytest` suite, safe cleanup script, and Exam Section `4.1` cheat sheet for **Lesson 7.6: A continuous evaluation pipeline in CI** in the *Google Cloud Certified Professional Agentic Architect* course.

All `google-agents-cli==1.16.0` evaluation gating flags (`--fail-under METRIC=SCORE`, `eval_config.yaml` `thresholds:`, `eval compare`, `infra cicd`), `google-adk[eval]==2.15.1` `TrajectoryEvaluator` mechanics, Cloud Build user-managed service account rules (`options.logging: CLOUD_LOGGING_ONLY`, trigger `--service-account` override), and IAM Workload Identity Federation prerequisites (`id-token: write`, `actions/checkout` before `google-github-actions/auth@v2`, numeric project number, repository-scoped `attribute_condition`, zero static JSON keys) were verified live against official public documentation and CLI binaries on **November 26, 2026**.

## Files in this kit

- [`kestrel_ci_eval/kestrel_pr_gate.py`](kestrel_ci_eval/kestrel_pr_gate.py) — Local/CI Stage 2 PR evaluation gate runner backed by real `google-adk[eval]==2.15.1` `TrajectoryEvaluator` (`IN_ORDER` + `EXACT`) across 3 Kestrel Couriers `Dispatch` cases:
  - `--scenario baseline`: passes all 3 cases (`tool_trajectory_avg_score = 1.00 >= 0.95`, `policy_cap_pass = 1.00 >= 1.00`, `CI GATE: PASS`, exit code `0`).
  - `--scenario regression`: drops `check_delay_credit` on `$68` escalation case `case_02_escalate_kc77204`, failing the build (`tool_trajectory_avg_score = 0.67 < 0.95`, `MISSING check_delay_credit`, `-0.33` delta, `CI GATE: BLOCKED`, exit code `1`).
  - Also supports `--mode live` (`agents-cli`, `adk-eval`, or `pytest` integration commands).
- [`kestrel_ci_eval/cloudbuild.yaml`](kestrel_ci_eval/cloudbuild.yaml) — Least-privilege Cloud Build PR gate: user-managed eval SA (`roles/aiplatform.user`, `roles/logging.logWriter`, `roles/storage.objectCreator`), `options.logging: CLOUD_LOGGING_ONLY`, Stage 1 `$0` `pytest` unit/security tests, Stage 2 `agents-cli eval run --fail-under` gate, failure-safe `gcloud storage cp` report upload, and original gate exit code propagation.
- [`kestrel_ci_eval/.github/workflows/eval-pr-gate.yml`](kestrel_ci_eval/.github/workflows/eval-pr-gate.yml) — Keyless GitHub Actions WIF workflow (`permissions: contents: read, id-token: write`, `actions/checkout@v4` before `google-github-actions/auth@v2`, numeric project number WIF provider, cached `uv`, Stage 1 + Stage 2 `--fail-under`, `if: always()` artifact upload, Stage 3 nightly cron sweep + `agents-cli eval compare`, zero static JSON SA keys).
- [`kestrel_ci_eval/evals/eval_config.yaml`](kestrel_ci_eval/evals/eval_config.yaml) — `agents-cli v1.16.0` evaluation config with explicit floors (`kestrel_tool_trajectory: 0.95`, `tool_use_quality: 0.90`, `final_response_quality: 0.85`).
- [`kestrel_ci_eval/test_ci_eval_lab.py`](kestrel_ci_eval/test_ci_eval_lab.py) & [`kestrel_ci_eval/pytest.ini`](kestrel_ci_eval/pytest.ini) — Stage 1 deterministic unit & security test suite (`7` tests validating YAML structure, WIF / zero-JSON-key enforcement, explicit thresholds, baseline exit `0`, regression exit `1`, ADK evaluator / dry-run wiring, and hygiene).
- [`kestrel_ci_eval/ci-eval-gate-card.md`](kestrel_ci_eval/ci-eval-gate-card.md) — Exam Section `4.1` cheat sheet covering the 3-stage CI evaluation pyramid, Cloud Build vs GitHub Actions WIF security rules, gate tooling / variance & cost controls, and four named Section `4.1` CI traps.
- [`kestrel_ci_eval/cleanup.sh`](kestrel_ci_eval/cleanup.sh) — Safe local artifact & cache cleanup script (`--dry-run` preview and default execute mode; confirms `$0.00/hr` ongoing idle cloud cost).

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_ci_eval

# 1. Stage 1 — Deterministic unit & CI security tests (<2s, $0 tokens)
uv run --with pyyaml --with pytest pytest -v -m "not live_eval" test_ci_eval_lab.py

# 2. Stage 2 — Baseline PR gate run (PASS, exit 0)
uv run --with "google-adk[eval]==2.15.1" python3 kestrel_pr_gate.py \
  --scenario baseline --mode local-ci --num-runs 2 \
  --report-out artifacts/eval_baseline.json

# 3. Stage 2 — Regression PR gate run (BLOCKED, exit 1)
uv run --with "google-adk[eval]==2.15.1" python3 kestrel_pr_gate.py \
  --scenario regression --mode local-ci --num-runs 2 \
  --compare-baseline artifacts/eval_baseline.json \
  --report-out artifacts/eval_candidate.json
echo "gate_exit=$?"

# 4. In-process JSON regression diff ($0 API calls)
uvx google-agents-cli==1.16.0 eval compare \
  artifacts/eval_baseline.json artifacts/eval_candidate.json

# 5. Preview and run clean local teardown
./cleanup.sh --dry-run && ./cleanup.sh
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (local ADK `TrajectoryEvaluator` + `pytest` + `agents-cli eval compare`; zero cloud resources provisioned unless you explicitly configure a Cloud Build trigger or WIF pool in your own project).
- **Cleanup:** Run `./cleanup.sh --dry-run && ./cleanup.sh` to clear local `artifacts/`, `.pytest_cache/`, and `__pycache__/` directories and verify `$0.00/hr` idle cost.

## Official documentation (verified 2026-11-26)

- **Agents CLI — Evaluation Guide (thresholds, `--fail-under`, `eval compare`):** https://google.github.io/agents-cli/guide/evaluation/
- **Agents CLI — CI/CD & Production Guide (`infra cicd`):** https://google.github.io/agents-cli/guide/cicd/
- **Agents CLI — Cost Guide:** https://google.github.io/agents-cli/guide/cost/
- **Cloud Build — Configure User-Specified Service Accounts (`CLOUD_LOGGING_ONLY`, trigger SA rule):** https://docs.cloud.google.com/build/docs/securing-builds/configure-user-specified-service-accounts
- **IAM — Workload Identity Federation with Deployment Pipelines:** https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines
- **`google-github-actions/auth` README:** https://github.com/google-github-actions/auth
- **Gemini Enterprise Agent Platform — Agent Evaluation:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/evaluation/agent-evaluation
- **ADK Evaluation (`adk eval`, `pytest` `AgentEvaluator`):** https://adk.dev/evaluate/
