# Lesson 7.7 — Evaluate in Production: Online Monitors and Quality Alerts

This folder contains the local Python `3.12+` stdlib drift-monitoring & IAM governance verifier, REST v1beta1 `OnlineEvaluator` monitor specs, Cloud Monitoring `AlertPolicy` JSON, idempotent provisioning and cleanup scripts, unit tests, and Exam Sections `4.1` / `4.2` governance card for **Lesson 7.7: Evaluate in production: online monitors and quality alerts** in the *Google Cloud Certified Professional Agentic Architect* course.

All Gemini Enterprise Agent Platform `OnlineEvaluator` REST v1beta1 schemas (`projects.locations.onlineEvaluators`), OpenTelemetry prompt/response capture requirements (`OTEL_SEMCONV_STABILITY_OPT_IN='gen_ai_latest_experimental'`, `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT='EVENT_ONLY'`, `semconvVersion >= "1.39.0"`), Cloud Monitoring quality alert parameters (`aiplatform.googleapis.com/online_evaluator/scores`, `ALIGN_MEAN`, `COMPARISON_LT`, `duration`), IAM permissions (`aiplatform.onlineEvaluators.{create,get,list,update,delete}` and `roles/monitoring.alertPolicyEditor`), and `google-cloud-agentplatform==2.10.0` (`client.evals.generate_loss_clusters`) were verified live against official public documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_online_monitors/monitor_config.json`](kestrel_online_monitors/monitor_config.json) — Verified `OnlineEvaluator` v1beta1 specs pairing a `10%` random baseline monitor (`maxEvaluatedSamplesPerRun: "50"`) with a `100%` slow-trace escalated monitor (`duration > 2.0s`, cap `"25"`), tracking `final_response_quality_v1`, `tool_use_quality_v1`, and `hallucination_v1` under OTel `semconvVersion: "1.39.0"` with Model Armor and Sensitive Data Protection governance.
- [`kestrel_online_monitors/alert_policy.json`](kestrel_online_monitors/alert_policy.json) — Declarative Cloud Monitoring `AlertPolicy` JSON on `aiplatform.googleapis.com/online_evaluator/scores` (`combiner: "OR"`, rolling 1-hour `ALIGN_MEAN` `3600s` < `0.85` sustained for `duration: "7200s"` = 2 consecutive windows).
- [`kestrel_online_monitors/provision_monitor_and_alerts.sh`](kestrel_online_monitors/provision_monitor_and_alerts.sh) — Idempotent workflow (`--step create-monitor | create-alert | bind-iam | verify | cleanup | all`, `--dry-run` default or `--apply`) creating REST v1beta1 monitors, the Cloud Monitoring alert policy, custom IAM role `kestrelOnlineMonitorAdmin` + `roles/monitoring.alertPolicyEditor` for Observability Admins, and read-only `roles/aiplatform.viewer` + `roles/monitoring.viewer` for app developers.
- [`kestrel_online_monitors/simulate_drift_monitor.py`](kestrel_online_monitors/simulate_drift_monitor.py) — Python `3.12+` stdlib verifier (`--step sample | score-windows | check-alert | iam-check | promote-to-golden | summary | all`) proving:
  - `NO_CONTENT` preflight failure vs `EVENT_ONLY` pass and `86.4%` judge-LLM cost savings (`6,000 -> 816` hourly calls, `100%` slow-trace coverage);
  - 6 rolling 1-hour windows where Window 2's transient `0.83` blip stays `PENDING (1/2)` with zero false pages while Windows 4–6 carrier `eta_epoch` schema drift (`0.96 -> 0.72`, `Incorrect Parameter Data Type`) fires incidents at Windows 5 and 6;
  - IAM separation of duties (`dispatch-dev` `DENY (403)` on edits, deletes, and alert mutes vs `overpriv-dev` `ALLOW [P4SA RISK]`);
  - PII-scrubbed golden set promotion (`9 -> 0` residual leaks written to `out/promoted_drift_cases.evalset.json`).
- [`kestrel_online_monitors/test_online_monitors.py`](kestrel_online_monitors/test_online_monitors.py) — 7 stdlib `unittest` checks verifying v1beta1 & Cloud Monitoring schemas, sampling math & `NO_CONTENT` guard, rolling streak blip immunity & sustained drift firing, IAM separation of duties, `9 -> 0` PII scrubbing, syntax (`py_compile`, `bash -n`), 76-column output width, and zero leaks.
- [`kestrel_online_monitors/online-monitors-governance-card.md`](kestrel_online_monitors/online-monitors-governance-card.md) — Exam Sections `4.1` / `4.2` study card contrasting Offline CI vs Online Monitors, stratified sampling & telemetry rules, alert tuning, IAM separation, the closed feedback loop, and four named exam traps.
- [`kestrel_online_monitors/cleanup.sh`](kestrel_online_monitors/cleanup.sh) — Safe teardown script (`--dry-run` default or `--apply`) suspending and deleting live `OnlineEvaluator` monitors, deleting Cloud Monitoring quality alert policies, clearing `out/`, and returning idle cloud cost to `$0.00/hr`.

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_online_monitors

# 1. Inspect stratified baseline & escalated OnlineEvaluator configs
jq '.baseline_monitor | {displayName, config, cloudObservability}' monitor_config.json
jq '.escalated_monitor | {displayName, config, cloudObservability}' monitor_config.json

# 2. Step 1 — Telemetry preflight (NO_CONTENT vs EVENT_ONLY) & 86.4% cost math
python3 simulate_drift_monitor.py --step sample

# 3. Step 2 & 3 — 6 rolling drift windows & blip-immune Cloud Monitoring alert evaluation
python3 simulate_drift_monitor.py --step score-windows
python3 simulate_drift_monitor.py --step check-alert

# 4. Step 4 — Provisioning dry-run & IAM separation of duties (DENY 403 vs P4SA RISK)
./provision_monitor_and_alerts.sh --step all --dry-run
python3 simulate_drift_monitor.py --step iam-check

# 5. Step 5 & 6 — PII-scrubbed Golden Set promotion (9 -> 0 leaks) & Hero summary
python3 simulate_drift_monitor.py --step promote-to-golden
python3 simulate_drift_monitor.py --step summary

# 6. Run all 7 stdlib unit tests
python3 test_online_monitors.py

# 7. Preview or run teardown back to $0.00/hr
./cleanup.sh --dry-run
```

To deploy live monitors and alerts in your own Google Cloud project, set `PROJECT_ID`, `REGION`, `QA_ADMIN`, and `DEV_VIEWER`, authenticate with `gcloud auth login`, run `./provision_monitor_and_alerts.sh --step all --apply`, and clean up afterward with `./cleanup.sh --apply`.

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (100% Python `3.12+` standard library offline lab; zero Google Cloud resources provisioned in `--dry-run` / local verification mode).
- **Live cleanup:** Run `./cleanup.sh --dry-run` to preview or `./cleanup.sh --apply` to suspend/delete `OnlineEvaluator` monitors, remove Cloud Monitoring alert policies, clear `out/`, and verify `$0.00/hr` ongoing idle cost.

## Official documentation (verified 2026-11-26)

- **Gemini Enterprise Agent Platform — Evaluate Online:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/evaluation/evaluate-online
- **Gemini Enterprise Agent Platform — Configure Quality Alerts:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/evaluation/quality-alerts
- **REST API Reference — `projects.locations.onlineEvaluators` (v1beta1):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/docs/reference/rest/v1beta1/projects.locations.onlineEvaluators
- **Gemini Enterprise Agent Platform — Runtime Tracing & OTel Capture:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/tracing
- **Cloud Observability — Collect Multimodal Prompts & Responses:** https://docs.cloud.google.com/stackdriver/docs/instrumentation/collect-view-multimodal-prompts-responses
- **Gemini Enterprise Agent Platform — View Evaluation Results & Loss Clusters:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/evaluation/view-results
- **IAM Roles & Permissions Reference (`aiplatform.onlineEvaluators.*`):** https://docs.cloud.google.com/iam/docs/roles-permissions/aiplatform
- **Cloud Monitoring Access Control:** https://docs.cloud.google.com/monitoring/access-control
- **Gemini Enterprise Agent Platform Pricing:** https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
