# Lesson 6.7 — Run a Fleet: Identity, Registry, Runtime and Policies Together

This folder contains the local stdlib Python 3.12 multi-team fleet policy simulator, unit test suite, and Exam Sections `3.3` & `5.1` governance reference card for **Lesson 6.7: Run a fleet: identity, registry, runtime and policies together** in the *Google Cloud Certified Professional Agentic Architect* course.

All governance, Agent Runtime, Agent Identity, Agent Registry (`$0.00 Always`), IAM evaluation order (`PAB -> IAM Deny -> IAM Allow`), Principal Access Boundary (Organization-level), MCP IAM Deny (`tool.isReadOnly == false`), Organization Policy (`constraints/vertexai.allowedModels` & `constraints/vertexai.allowedPartnerModelFeatures`), and Agent Gateway details were verified against official `docs.cloud.google.com` documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_fleet_workbench/fleet_policy_simulator.py`](kestrel_fleet_workbench/fleet_policy_simulator.py) — Deterministic stdlib 4-pillar policy engine (`evaluate_fleet_call`) and CLI (`topology`, `trace-call [--scenario 1..5]`, `diagnose [--code 404-global|401-oidc|403-redeploy|403-viewer|403-pab]`, `scenarios`, `traps`) modeling Kestrel Couriers' autonomous multi-team fleet (`Dispatch -> Claims [A2A] -> Customs [Cloud Run MCP]`) plus out-of-boundary `Finance` and `Platform/Compliance`.
- [`kestrel_fleet_workbench/test_fleet_workbench.py`](kestrel_fleet_workbench/test_fleet_workbench.py) — 7 stdlib unit tests verifying all 5 scenario verdicts, PAB-beats-IAM-Allow precedence (and the Org-required rule), IAM-Deny-beats-IAM-Allow + `vertexai.allowedModels` Org Policy enforcement, `roles/agentregistry.viewer != invoke` & URN rejection, all 5 diagnostic failure modes, CLI layout bounds (`<= 76 cols x 24 rows`), `py_compile`, and card code-block formatting.
- [`kestrel_fleet_workbench/fleet-governance-architecture-card.md`](kestrel_fleet_workbench/fleet-governance-architecture-card.md) — Concise Exam Sections `3.3` & `5.1` reference card covering the 4-pillar fleet stack, 4 layered policies & evaluation order, Four-Layer Diagnostic Order flowchart, and five named exam traps.

## Quick start (local, `$0.00/hr`, zero external dependencies)

```bash
cd kestrel_fleet_workbench

# 1. Inspect Kestrel's multi-team fleet topology & 4 governance pillars
python3 fleet_policy_simulator.py topology

# 2. Run the live 3-team healthy path vs Finance PAB block scoreboard
python3 fleet_policy_simulator.py trace-call

# 3. Walk all 5 exam & failure scenarios
python3 fleet_policy_simulator.py scenarios
python3 fleet_policy_simulator.py trace-call --scenario 1
python3 fleet_policy_simulator.py trace-call --scenario 2
python3 fleet_policy_simulator.py trace-call --scenario 3
python3 fleet_policy_simulator.py trace-call --scenario 4
python3 fleet_policy_simulator.py trace-call --scenario 5

# 4. Walk the Four-Layer Diagnostic Matrix and specific failure traces
python3 fleet_policy_simulator.py diagnose
python3 fleet_policy_simulator.py diagnose --code 401-oidc
python3 fleet_policy_simulator.py diagnose --code 404-global

# 5. Review the five named Section 3.3 & 5.1 exam traps
python3 fleet_policy_simulator.py traps

# 6. Run all 7 unit tests
python3 -m unittest -v test_fleet_workbench.py
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (100% Python 3.12 standard library; zero cloud resources created).
- **Cleanup:** Remove `__pycache__` if desired (`find . -name '__pycache__' -type d`).

## Official documentation (verified 2026-11-26)

- **Govern your agents:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern
- **Agent Registry overview:** https://docs.cloud.google.com/agent-registry/overview
- **IAM policy types & evaluation order:** https://docs.cloud.google.com/iam/docs/policy-types
- **Principal Access Boundary policies:** https://docs.cloud.google.com/iam/docs/principal-access-boundary-policies
- **Prevent read-write MCP tool use:** https://docs.cloud.google.com/mcp/prevent-read-write-tool-use
- **Agent Gateway overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/agent-gateway-overview
- **Organization policy constraints:** https://docs.cloud.google.com/organization-policy/reference/org-policy-constraints
