# Lesson 8.7 — Troubleshoot Loops, Slow Tools and Failures

This folder contains the local Python `3.12+` / `google-adk==2.15.1` troubleshooting workbench, loop-breaker `BasePlugin`, unit test suite, cleanup script, and Exam Section `4.2` field card for **Lesson 8.7: Troubleshoot loops, slow tools and failures** in the *Google Cloud Certified Professional Agentic Architect* course.

All ADK `2.15.1` runtime guards (`RunConfig.max_llm_calls`, `LlmCallsLimitExceededError`, `LoopAgent.max_iterations`, `App(plugins=[BasePlugin])`, `ToolThreadPoolConfig`) and official Google Cloud failure signatures (`PORT=8080` / `REASONING_ENGINE_BUILD_FAILED`, IAM `403` / `AGENT_IDENTITY` `secret_env`, VPC-SC `403` `vpcServiceControlsUniqueIdentifier`, `429 RESOURCE_EXHAUSTED` Standard PayGo / DSQ + `:streamQuery` camelCase `errorCode`, `400 FAILED_PRECONDITION` CMEK / immutable fields, and Cloud Run `504` / OOM `SIGKILL` exit `137`) were verified live against official documentation on **November 26, 2026**.

## Files in this kit

- [`loop_breaker_plugin.py`](loop_breaker_plugin.py) — Real `google-adk==2.15.1` `BasePlugin` (`DispatchLoopBreakerPlugin`), `build_safe_run_config`, `build_guarded_adk_app` (`App(plugins=[...])`), `run_tool_with_timeout`, `bounded_backoff_delays`, and `parse_stream_chunk_error` (with clean stdlib fallback when ADK is not installed).
- [`triage_workbench.py`](triage_workbench.py) — Runnable CLI (`--step loop | slow-tool | errors | playbook | all`) demonstrating in-flight loop containment, OpenTelemetry trace waterfall attribution (`4.80s -> 1.10s`, `-77.1%`), idempotent read backoff vs non-idempotent write refusal, and all six Google Cloud failure signatures with CLI verification commands.
- [`troubleshoot-field-card.md`](troubleshoot-field-card.md) — Concise Exam Guide Section `4.2` field card covering ADK `2.15.1` hard bounds, trace triage rules, all six Google Cloud error signatures, and the four named Section `4.2` exam traps.
- [`test_troubleshoot_lab.py`](test_troubleshoot_lab.py) — 8 unit tests verifying `build_safe_run_config`, loop-breaker tripping on call `#3`, duplicate non-idempotent write refusal, live `google-adk==2.15.1` `Runner` + `App(plugins=[...])` with zero deprecation warnings + `LlmCallsLimitExceededError`, async timeout + idempotent backoff recovery, trace math + `:streamQuery` camelCase `errorCode` parsing, all six error signatures, and `cleanup.sh` invariants.
- [`cleanup.sh`](cleanup.sh) — Local cleanup script (`--dry-run` / `--apply`) verifying zero deployed cloud resources and `$0.00/hr` idle cost.

## Quick start (local, `$0.00/hr`)

```bash
# 1. Stop a runaway Dispatch loop in-flight under live ADK 2.15.1
uv run --with "google-adk==2.15.1" python3 triage_workbench.py --step loop

# 2. Isolate an 81.2% slow-tool bottleneck in a trace waterfall + safe backoff
python3 triage_workbench.py --step slow-tool

# 3. Decode all 6 Google Cloud failure signatures straight to CLI log queries
python3 triage_workbench.py --step errors

# 4. Print the unified triage playbook & Module 8 marquee trap
python3 triage_workbench.py --step playbook

# 5. Run all 8 unit tests under live google-adk==2.15.1 (or stdlib unittest)
uv run --with "google-adk==2.15.1" --with pytest pytest -v test_troubleshoot_lab.py
python3 -m unittest -v test_troubleshoot_lab.py

# 6. Verify $0.00/hr local cleanup
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (runs locally using Python `3.12+` and optional `uv run --with "google-adk==2.15.1"`; zero cloud resources provisioned).
- Run `./cleanup.sh --apply` to remove local `__pycache__` and `.pytest_cache` directories.

## Official documentation (verified 2026-11-26)

- **Gemini Enterprise Agent Platform — Troubleshooting Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/troubleshooting
- **Gemini Enterprise Agent Platform — Troubleshoot Deploying an Agent:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/troubleshooting/agent-deployment
- **Gemini Enterprise Agent Platform — Troubleshoot Using an Agent:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/troubleshooting/agent-usage
- **Gemini Enterprise Agent Platform — Use an ADK Agent:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/use-an-adk-agent
- **Gemini Enterprise Agent Platform — Manage Agent Access & CMEK:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/manage-agent-access
- **Gemini Enterprise Agent Platform — Standard PayGo (formerly DSQ):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/standard-paygo
- **Gemini Enterprise Agent Platform — Error Code 429:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/deploy/error-code-429
- **Cloud Run — Troubleshooting:** https://docs.cloud.google.com/run/docs/troubleshooting
- **Cloud Run — Request Timeouts:** https://docs.cloud.google.com/run/docs/configuring/request-timeout
- **VPC Service Controls — Troubleshooting:** https://docs.cloud.google.com/vpc-service-controls/docs/troubleshooting
- **Agent Development Kit (ADK) — Plugins & Runtime:** https://adk.dev/plugins/
