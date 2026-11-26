# Exam 4.1 / 4.2 Card: Online Monitors, Quality Alerts & IAM

## 1. Offline CI (L7.6) vs Online Production Monitoring (L7.7)
| Dimension   | Offline CI Gate (L7.6)     | Online Monitor (L7.7)        |
|-------------|----------------------------|------------------------------|
| Trigger     | Every PR / merge to main   | Fixed 10-min production loop |
| Data source | Static Golden EvalSet      | Live Cloud Trace + Logging   |
| Catches     | Code / prompt regressions  | Silent input / API drift     |
| Cost lever  | Dataset size per commit    | Sampling % + maxSamples/run  |
| Action      | Exit 1 blocks PR merge     | Cloud Monitoring incident    |

## 2. Stratified Sampling & Telemetry Governance
- Baseline monitor: `10%` random (`maxEvaluatedSamplesPerRun: "50"`).
- Escalated monitor: `100%` filtered (`duration > 2.0s`, cap `"25"`).
- Required ADK env vars (`semconvVersion >= "1.39.0"`):
  `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY=true`
  `OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_latest_experimental`
  `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=EVENT_ONLY`
- Sensitive data: govern with Model Armor + Sensitive Data Protection.

## 3. Cloud Monitoring Alerting & IAM Separation of Duties
- Metric: `aiplatform.googleapis.com/online_evaluator/scores`
- Label:  `metric.labels.evaluation_metric_name`
- Tuning: `ALIGN_MEAN` over `3600s` + sustained `duration` (2 windows)
  blocks single-trace noise while firing fast on true drift `< 0.85`.
- Viewer (devs): `roles/aiplatform.viewer` + `roles/monitoring.viewer`
  (only `.get`/`.list`; cannot edit sampling or mute alerts).
- Admin (QA/SRE): custom role with `aiplatform.onlineEvaluators.*`
  + `roles/monitoring.alertPolicyEditor`.

## 4. Feedback Loop & 4 Named Exam Traps (Section 4.1 / 4.2)
Loop: Live Traces -> Stratified Online Monitor -> Quality Alert
      -> generate_loss_clusters -> PII-Scrub -> L7.1 Golden -> L7.6 CI

- TRAP 1 (NO_CONTENT Blind Monitor): Enabling telemetry alone omits
  prompts/responses; unset or `NO_CONTENT` (without GCS upload hook)
  leaves the online monitor blind with zero usable payload content.
- TRAP 2 (100% Unbounded Sampling): Setting `percentage: 100` with
  `maxEvaluatedSamplesPerRun: "0"` scales judge-LLM spend linearly
  with every traffic burst. Always pair percentage + per-run cap.
- TRAP 3 (Single-Trace Pager Fatigue): Alerting on `duration: "0s"`
  or one bad trace wakes on-call for isolated noise; require sustained
  rolling-window breaches (`ALIGN_MEAN` + multi-window `duration`).
- TRAP 4 (P4SA Privilege Escalation): `OnlineEvaluator` runs under the
  project P4SA. Even `roles/aiplatform.user` includes
  `aiplatform.onlineEvaluators.create`, letting a dev attach a monitor
  to ANY agent in the project or silence SLA alerts. Restrict creation
  to authorized observability admins (or block with an IAM Deny rule).
