# Exam Section 4.1 Cheat Sheet — Continuous Evaluation in CI

## 1. Three-Stage Continuous Evaluation Pyramid
Stage | Trigger      | Speed / Cost  | What Runs
------|--------------|---------------|------------------------------------
1     | Every commit | <5s, $0       | Unit tests (tools, schemas, WIF)
2     | Pull request | 1-3m, low     | 10-15 critical tool-exec cases +
      |              |               | --fail-under thresholds (exit 1)
3     | Nightly      | 10-30m, batch | 200+ golden + multi-turn scenarios
      |              |               | + eval compare vs main baseline

## 2. CI Authentication Security (Least Privilege — ZERO JSON Keys!)
Runner         | Auth Mechanism & Key Security Rules
---------------|----------------------------------------------------------
Cloud Build    | User-managed eval SA (roles/aiplatform.user,
               | roles/logging.logWriter, roles/storage.objectCreator).
               | Set options.logging: CLOUD_LOGGING_ONLY. On triggers,
               | trigger --service-account overrides cloudbuild.yaml SA.
GitHub Actions | Workload Identity Federation (WIF): permissions
               | id-token: write, actions/checkout BEFORE
               | google-github-actions/auth@v2 (@v3 also available),
               | project NUMBER in provider path, repo attribute_condition,
               | ZERO exported JSON SA keys in GitHub Secrets!

## 3. Gate Tooling & Variance / Cost Controls
- agents-cli eval run --fail-under METRIC=SCORE (or thresholds: in
  eval_config.yaml) -> saves JSON/HTML before exiting 1 on miss or error.
- agents-cli eval compare BASE.json CAND.json -> in-process metric diff.
- agents-cli infra cicd -> Terraform plan/apply for Cloud Build or GHA.
- ADK route: adk eval --num_runs 2 or pytest AgentEvaluator.evaluate().
- Tame flakiness & spend: num_runs >= 2, pin model snapshots
  (gemini-3.8-flash / gemini-3.5-flash-lite), cache uv, fast PR smoke set.

## 4. Four Named Exam Section 4.1 CI Traps
1. Static JSON Key Trap: storing exported SA key JSON in GitHub Secrets
   instead of keyless Workload Identity Federation (WIF).
2. Single-Run Flakiness Trap: num_runs=1 makes CI randomly red or lets a
   lucky pass hide drift; run num_runs >= 2 with mean/pass thresholds.
3. Unthresholded Green Build Trap: running agents-cli eval run without
   thresholds: or --fail-under prints NOT GATED and exits 0 on regressions!
4. Text-Only Blindness Trap: grading only final text misses dropped tool
   calls (like skipping check_delay_credit); gate tool_trajectory + quality.
