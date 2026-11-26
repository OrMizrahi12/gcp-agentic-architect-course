# Lesson 8.10 — Exam Drill: Deploy and Operate

Module 8 capstone drill covering **Exam Guide Section 4.2** (*Deploying and scaling production workloads*, part of Section 4 ~22% weight): three-way runtime limits across Agent Runtime, Cloud Run Services/Jobs/Worker Pools, and GKE Autopilot/Standard; safe release pipelines (`@sha256:` digests, Cloud Deploy `Target.requireApproval` + `roles/clouddeploy.approver`, zero-rebuild `--to-revisions=PREV=100` rollback) and OpenTelemetry observability (`--otel_to_cloud`, `NO_CONTENT` vs `EVENT_ONLY`, structured `logging.googleapis.com/trace`, `execute_tool` vs `call_llm` spans); in-flight loop breakers (`RunConfig(max_llm_calls>0)`, `BasePlugin` on `App(plugins=[...])`, `LoopAgent(max_iterations)`), VPC-SC `403` vs Standard PayGo (formerly DSQ) `429` triage; `client.evals.generate_loss_clusters` (`global` only), tool-layer drift normalization, RAG metadata filtering, and stable GA model pinning; and all six Google Cloud consumption options (Provisioned Throughput, Priority PayGo `1.8x`, Standard PayGo `1.0x`, Flex PayGo `0.5x`, Deferred Tier `0.5x`, and regional Batch Inference `0.5x` stacking with implicit caching up to `97.5%` off on Gemini 4) plus prefix caching, `EventsCompactionConfig`, and Gemini 4 `thinking_level`. All APIs, flags, limits, and IAM roles are verified against official ADK `2.15.1`, Agents CLI `1.16.0`, and Google Cloud documentation (`2026-11-26`).

## Files in This Kit

- **`section4_2_drill.py`** — Self-contained Python 3 standard-library interactive terminal drill (zero cloud account or third-party packages required). Walks through **5 original Section 4.2 exam scenarios** (`Q1=B · Q2=D · Q3=A · Q4=C · Q5=B`) across 6 structured elimination stages (`READ` -> `CONSTRAINT` -> `ELIM 1..3/3` -> `VERIFIED`), plus the Deploy & Operate Selector matrix, `5 / 5 VERIFIED` scorecard, and Five Named Traps recap.
- **`test_section4_2_drill.py`** — Standard-library `unittest` suite (`8/8` checks) verifying layout width/height (`<= 76x24`), balanced answer distribution, terminal cursor hide/restore safety, selector width, and CLI flags.
- **`deploy-operate-selector.md`** — Printable and terminal-friendly (`<= 76` columns) Section 4.2 Runtime, Release, Troubleshooting & Six Consumption Options Selector Card, all five named Module 8 traps, and the full 5-question / 20-option elimination key.

## Running the Drill and Tests Locally

```bash
# Run the interactive terminal drill
# Keys: Enter/Space: next | b: back | m: matrix | 1-5: jump to Q | s: scorecard | t: traps | q: quit
python3 section4_2_drill.py

# Jump straight to one screen or run the layout self-check
python3 section4_2_drill.py --screen matrix
python3 section4_2_drill.py --check-layout

# Run the unit test suite (8/8 checks)
python3 -B -m unittest -v test_section4_2_drill.py

# Print the terminal-sized quick-reference tables
sed -n '9,28p' deploy-operate-selector.md    # Runtime & Release Selector
sed -n '34,55p' deploy-operate-selector.md   # Troubleshooting & Six Consumption Tiers
```

## Three Section 4.2 Operating Boundaries

1. **Stateful Runtime Boundary (Agent Runtime vs Cloud Run vs GKE):** Agent Runtime manages ADK sessions and Memory Bank (`adk deploy agent_engine`, `DELETE ?force=true` wipes Sessions/Memory/SPIFFE), but supports `0` GPUs, `0` custom MCP servers, caps `max_instances=100` under VPC-SC/PSC-I, and rejects regional CMEK on `global`/`us`/`eu`. Cloud Run Services host private Streamable HTTP MCP servers and up to `1` GPU with a hard `60-min` (`3600 s`) request cap and require `--session_service_uri` (`DatabaseSessionService` via `google-adk[db]` or `agentengine://`) because `--session-affinity` does not save in-memory state; pair with Cloud Run Jobs (`<= 168 h`) for long batches and Worker Pools for non-HTTP pull workloads. Reserve GKE Autopilot/Standard for multi-GPU/TPU open-weight vLLM models (`GKE Inference Gateway`), gVisor sandboxes, and StatefulSets. Gemini models are API-only and can never be self-hosted on Cloud Run or GKE.
2. **In-Flight Circuit Breaker & Production Triage:** Pin immutable `@sha256:` digests, enforce Cloud Deploy `Target.requireApproval: true` with `roles/clouddeploy.approver` (`releaser` and `operator` both omit `approve`), roll back zero-rebuild with `--to-revisions=PREV=100`, and inspect `--otel_to_cloud` traces (`execute_tool` vs `call_llm`, structured `logging.googleapis.com/trace`, `EVENT_ONLY` opt-in). A Cloud Monitoring duration alert never stops a runaway reasoning loop — bound execution in-flight with `RunConfig(max_llm_calls>0)` (`<= 0` disables), `BasePlugin` on `App(plugins=[...])` (`Runner(plugins=...)` deprecated), and `LoopAgent(max_iterations)`. Separate VPC-SC `403` (`vpcServiceControlsUniqueIdentifier`) from IAM `403`, mitigate Standard PayGo (formerly DSQ) `429` bursts with `global` + jitter backoff (no fixed QIR), and run `client.evals.generate_loss_clusters` in `global` only to fix tool-layer drift and RAG metadata filters before pinning a stable GA model in CI.
3. **Consumption Tier Fit (All Six Tiers & Gemini 4 Limits):** Cover steady baseline load with Provisioned Throughput (GSU SLA) and spill bursts to Priority PayGo (`1.8x`, zero ramp-up, `10M`/`50M` TPM). For low-cost `0.5x` async workloads, regional Batch Inference supports EU residency and Gemini 4 while stacking with implicit caching up to `97.5%` off; Flex PayGo (`0.5x`, `<= 30 min`) is global-only and supports Gemini 3.8 Flash and earlier only (not Gemini 4), and Deferred Tier (`0.5x`, `7 d` state) supports Gemini 4 on `global` only. Keep static prefixes first, compact long histories with ADK `EventsCompactionConfig`, and configure Gemini 4 with `thinking_level` (`thinking_budget` returns HTTP `400`, and `MINIMAL` is unsupported on Gemini 4).
