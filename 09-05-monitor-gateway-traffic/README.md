# Lesson 9.5 — Monitor Traffic and Track Agents Through the Gateway

This folder contains the standalone Kestrel Couriers Agent Gateway telemetry workbench, correlated 4-hop Cloud Logging + Cloud Trace + Cloud Monitoring dataset, Exam Section `5.1` quick-reference card, dry-run cleanup script, and automated 7-test suite for **Lesson 9.5: Monitor traffic and track agents through the gateway** in the *Google Cloud Certified Professional Agentic Architect* course.

Every Google Cloud Logging resource (`networkservices.googleapis.com/Gateway`, `gateway_requests`, IAP `cloudaudit.googleapis.com/data_access`, Model Armor `sanitize_operations`), W3C `traceparent` / `tracestate` propagation rule, `telemetryPolicies` (`parentBasedSampling.enabled: true`) and four `roles/cloudtrace.agent` IAM principals, Model Armor `apply_guardrail` span structure, SPIFFE + 3LO (`is_agentic=true`) dual attribution model, Cloud Monitoring metrics (`agentgateway/total_latencies`, `https/request_count` sliced by `DENY`), Observability Analytics `_Default` upgrade requirement, locked WORM bucket (`1–3,650` days vs 30-day `_Default`), and Organization Log Router Sink syntax was verified live against official documentation on **November 26, 2026**.

## Files in this kit

- [`sample_gateway_events.json`](sample_gateway_events.json) — Correlated Cloud Logging, Cloud Trace (7 spans: `4 GATEWAY + 2 AGENT_SDK + 1 MODEL_ARMOR`), and Cloud Monitoring dataset for one Kestrel Couriers multi-agent incident (`trace_id: 4bf92f3577b34da6a3ce929d0e0e4736`) spanning `kestrel-triage-agent`, `kestrel-refund-agent`, `kestrel-billing-mcp`, and blocked `shadow-export-mcp` (`403 DENY`, `UNREGISTERED_DESTINATION`, Model Armor `MATCH_FOUND`).
- [`gateway_tracker.py`](gateway_tracker.py) — Stdlib Python 3 CLI (`--step logs | hops | identity | queries | all`, `--json`) reconstructing the 4-hop `trace_id` graph, validating W3C `traceparent` continuity and orphan-root detection, attributing SPIFFE caller identities and 3LO end-user delegation per hop, isolating the hijacked culprit behind parcel note `KST-4491`, and printing copy-pasteable Cloud Logging, Dry-Run, Model Armor, Cloud Monitoring, and WORM / Org BigQuery Sink queries.
- [`gateway-monitoring-card.md`](gateway-monitoring-card.md) — One-page Exam Section `5.1` field card comparing Agent Gateway Telemetry vs Agent SDK Telemetry, W3C `traceparent` multi-hop rules, exact log streams & metrics, and four named Section `5.1` traps.
- [`cleanup.sh`](cleanup.sh) — `--dry-run` (default) / `--apply` teardown script confirming `$0.00/hr` idle cloud spend and documenting exact `gcloud` deletion commands for optional lab telemetry policies and log sinks.
- [`test_gateway_tracker.py`](test_gateway_tracker.py) — 7 unit tests verifying 4-hop trace graph reconstruction, broken `traceparent` detection, SPIFFE caller attribution, Hop 3 dual user+agent attribution, Hop 4 blocked shadow-MCP detection, exact Cloud Logging / Monitoring / WORM filter syntax, 76-column display widths, shell syntax, and file hygiene.

## Quick start (local, `$0.00`)

Works out of the box with Python 3 standard library only (no cloud project or paid API required):

```bash
# 1. Step 1: Inspect the 4-hop Agent Gateway Cloud Logging table
python3 gateway_tracker.py --step logs

# 2. Step 2: Reconstruct the unified 7-span W3C traceparent graph
python3 gateway_tracker.py --step hops

# 3. Step 3: Prove SPIFFE caller identity, Hop 3 dual attribution, and Hop 4 culprit
python3 gateway_tracker.py --step identity

# 4. Step 4: Print copy-pasteable Logs Explorer, Dry-Run, Model Armor & WORM/SIEM queries
python3 gateway_tracker.py --step queries

# 5. Review the Exam Section 5.1 quick-reference card (Gateway vs SDK + 4 Traps)
cat gateway-monitoring-card.md

# 6. Preview the dry-run cleanup check ($0.00/hr idle)
./cleanup.sh --dry-run

# 7. Run all 7 unit tests (stdlib Python 3 or pytest via uv)
python3 -m unittest test_gateway_tracker.py -v
# Optional with pytest:
# uv run --with pytest pytest -v test_gateway_tracker.py
```

## Cost & cleanup

- **Local execution cost:** `$0.00` (pure local stdlib CLI and static JSON telemetry fixtures; zero cloud resources provisioned).
- If you optionally import a Cloud Trace telemetry policy (`gcloud beta network-services telemetry-policies import`) or create a BigQuery Log Router sink in your own Google Cloud project, run `./cleanup.sh --apply` afterward to remove them cleanly (`$0.00/hr` idle).

## Official documentation (verified 2026-11-26)

- **Monitor traffic through Agent Gateway:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/monitor-agent-gateway
- **Audit dry-run policy violations across controls:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/dry-run-report
- **View Model Armor trace spans:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/view-model-armor-spans
- **Monitor content security:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/monitor-content-security
- **Agent Gateway Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/agent-gateway-overview
- **Cross-Cloud Agent Gateway Observability:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/agents/governance/agent-gateway-cross-cloud/observability
- **Agent Observability Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/observability/overview
- **Agent Identity Overview:** https://docs.cloud.google.com/iam/docs/agent-identity-overview
- **Cloud Trace Context (`traceparent` / `tracestate`):** https://docs.cloud.google.com/trace/docs/trace-context
- **Cloud Monitoring `networkservices.googleapis.com` Metrics:** https://docs.cloud.google.com/monitoring/api/metrics_gcp_i_o
- **Aggregated Log Router Sinks:** https://docs.cloud.google.com/logging/docs/export/aggregated_sinks
