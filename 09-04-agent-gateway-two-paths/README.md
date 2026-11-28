# Lesson 9.4 — Agent Gateway: The Two Paths

This folder contains the standalone Kestrel Couriers Agent Gateway workbench, live-verified `gcloud` YAML manifests, dry-run setup and dependency-order cleanup scripts, Exam Section `5.1` quick-reference card, and automated 9-test suite for **Lesson 9.4: Agent Gateway: the two paths** in the *Google Cloud Certified Professional Agentic Architect* course.

Every Google Cloud Agent Gateway API (`networkservices.googleapis.com`), YAML field (`googleManaged.governedAccessPath: CLIENT_TO_AGENT | AGENT_TO_ANYWHERE`, regional `registries` link up to `5,000` resources), IAP `AuthzExtension` rule (`iapPolicyVersion: "V2"`, `iamEnforcementMode: "DRY_RUN"` vs omitting `iamEnforcementMode` for active enforcement in CLI/Terraform/REST), Logs Explorer dry-run filter (`cloudaudit.googleapis.com/data_access`, `dryRun=true`, `granted=false`), Agent Runtime binding guard (`identity_type=AGENT_IDENTITY`, `trafficSplitAlwaysLatest` revision archival, `498` missing-platform-API caution), `$0.085 / 15,000` egress call pricing (`$0.00/hr` idle), and four look-alike eliminations was verified live against official documentation on **November 26, 2026**.

## Files in this kit

- [`gateway_client_to_agent.yaml`](gateway_client_to_agent.yaml) — Path 1 (`CLIENT_TO_AGENT`, inbound/ingress) `gcloud network-services agent-gateways import` manifest (skips Agent Registry, pass-through default, optional `CONTENT_AUTHZ` Model Armor).
- [`gateway_agent_to_anywhere.yaml`](gateway_agent_to_anywhere.yaml) — Path 2 (`AGENT_TO_ANYWHERE`, outbound/egress) manifest linked to a single regional Agent Registry (`//agentregistry.googleapis.com/projects/kestrel-paa-lab/locations/us-central1`, default-deny until `AuthzPolicy` + IAM UAP authorize traffic).
- [`iap_authz_extension_dryrun.yaml`](iap_authz_extension_dryrun.yaml) — IAP `AuthzExtension` (`iapPolicyVersion: "V2"`, `failOpen: false`) with `iamEnforcementMode: "DRY_RUN"` to audit live traffic without blocking workloads.
- [`iap_authz_extension_enforce.yaml`](iap_authz_extension_enforce.yaml) — IAP `AuthzExtension` for active enforcement with `iamEnforcementMode` intentionally omitted per the live IAP API validator rule for CLI, Terraform, and REST.
- [`iap_authz_policy.yaml`](iap_authz_policy.yaml) — Network Security `AuthzPolicy` (`policyProfile: REQUEST_AUTHZ`, `action: CUSTOM`) attaching the `kestrel-iap` extension to `kestrel-egress`.
- [`setup_agent_gateway.sh`](setup_agent_gateway.sh) — `--dry-run` (default) / `--apply` deployment script enabling the 6 minimum APIs, importing both gateways, deploying IAP in `DRY_RUN`, creating/binding the UAP (`iap.googleapis.com/resources.egressViaIAP`), printing the Logs Explorer audit query, and promoting to Enforce.
- [`cleanup.sh`](cleanup.sh) — `--dry-run` (default) / `--apply` teardown script executing Google Cloud's strict reference-tracked deletion order: Disassociate Agent Runtime -> Delete IAM UAP binding & policy -> Delete `AuthzPolicy` **FIRST** -> Delete `AuthzExtension` **SECOND** -> Delete both `AgentGateway` resources **LAST** (`$0.00/hr` idle).
- [`gateway_simulator.py`](gateway_simulator.py) — Stdlib Python 3 CLI (`--step paths | registry | dryrun | enforce | lookalikes | all`, `--json`) demonstrating Path 1 vs Path 2, Agent Registry vs Agent Gateway, `DRY_RUN` `WOULD_DENY` audit logs (`customs.kestrel.internal` + `shadow-refunds.example.com`), `ENFORCED` `200 ALLOWED` vs `403 DENIED_BY_AGENT_GATEWAY`, `498` missing-platform-API failure, `trafficSplitAlwaysLatest` revision archival guard, and all 4 look-alike eliminations.
- [`agent-gateway-paths-card.md`](agent-gateway-paths-card.md) — One-page Exam Section `5.1` field card covering the Two-Path matrix, Gateway vs Registry, Dry-Run to Enforce lifecycle, 4 look-alike proxies, and 4 named exam traps.
- [`test_agent_gateway_lab.py`](test_agent_gateway_lab.py) — 9 unit tests verifying all YAML schemas, `DRY_RUN` vs `ENFORCE` extension rules, Registry/exact-hostname matching, inbound & outbound state transitions (`200`, `WOULD_DENY`, `403`, `498`), runtime binding archival guard, 4 look-alikes, shell syntax & teardown order, screen widths, and file hygiene.

## Quick start (local, `$0.00`)

Works out of the box with Python 3 standard library only (no cloud project or paid API required):

```bash
# 1. Step 1: Inspect both gateway manifests and run the two-path + runtime binding simulation
cat gateway_client_to_agent.yaml
cat gateway_agent_to_anywhere.yaml
python3 gateway_simulator.py --step paths

# 2. Step 2: Separate Agent Registry (catalog) from Agent Gateway (enforcer)
python3 gateway_simulator.py --step registry

# 3. Step 3: Inspect the DRY_RUN extension and audit live traffic without blocking
cat iap_authz_extension_dryrun.yaml
python3 gateway_simulator.py --step dryrun

# 4. Step 4: Inspect the Enforce extension (iamEnforcementMode omitted) and hard-block shadow MCP (403)
cat iap_authz_extension_enforce.yaml
python3 gateway_simulator.py --step enforce

# 5. Step 5: Eliminate all four Module 9 look-alike proxies and review the Section 5.1 card
python3 gateway_simulator.py --step lookalikes
cat agent-gateway-paths-card.md

# 6. Preview the full gcloud setup and dependency-order cleanup commands (dry-run)
./setup_agent_gateway.sh --dry-run
./cleanup.sh --dry-run

# 7. Run all 9 unit tests (stdlib Python 3 or pytest via uv)
python3 -m unittest test_agent_gateway_lab.py -v
# Optional with pytest:
# uv run --with pyyaml --with pytest pytest -v test_agent_gateway_lab.py
```

## Cost & cleanup

- **Local execution cost:** `$0.00` (pure local stdlib CLI and dry-run scripts; zero cloud resources provisioned).
- **Cloud billing:** Agent Registry is `$0.00 Always`. Agent Gateway (`AGENT_TO_ANYWHERE`) bills `1 Agent Compute vCPU-h ($0.085)` per `15,000` API calls or authorization requests, prorated hourly per project (`$0.00/hr` idle).
- If you run `./setup_agent_gateway.sh --apply` against your own Google Cloud project, run `./cleanup.sh --apply` afterward to delete `AuthzPolicy` first, `AuthzExtension` second, and both `AgentGateway` resources last (`$0.00/hr` idle).

## Official documentation (verified 2026-11-26)

- **Agent Gateway Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/agent-gateway-overview
- **Google-Managed Agent Gateway Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/agent-gateway-managed-overview
- **Set Up Agent Gateway:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/set-up-agent-gateway
- **Route Agent Runtime Traffic through Agent Gateway:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-gateway-runtime-deploy
- **Delegate Authorization on Agent Gateway:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/delegate-authorization
- **Audit Dry-Run Policy Violations:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/dry-run-report
- **Configure IAM Unified Access Policies:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/configure-iam-policies-uap
- **Manage Agent Gateways:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/manage-agent-gateways
- **Agent Registry Overview:** https://docs.cloud.google.com/agent-registry/overview
- **Gemini Enterprise Agent Platform Pricing:** https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
- **`gcloud network-services agent-gateways` Reference:** https://docs.cloud.google.com/sdk/gcloud/reference/network-services/agent-gateways
