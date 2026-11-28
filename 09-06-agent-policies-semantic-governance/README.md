# Lesson 9.6 — Agent Policies: Access Rules, Semantic Governance and the Registry

This folder contains the standalone Kestrel Dispatch 3-layer Agent Gateway policy workbench, IAM Unified Access Policy (UAP V2) YAML, Agent Registry allowlist JSON, Semantic Governance policy YAML, Exam Section `5.1` quick-reference card, dry-run cleanup script, and automated 5-test suite for **Lesson 9.6: Agent policies: access rules, semantic governance and the registry** in the *Google Cloud Certified Professional Agentic Architect* course.

Every IAM v3 Unified Access Policy rule (`ALLOW` + `DENY` where `DENY` overrides `ALLOW`, GA `iap.googleapis.com/resources.egressViaIAP`, `constraints/iam.managed.disableAccessPolicyBindings`, `iamEnforcementMode: "DRY_RUN"` key removal), UAP V2 CEL attribute (`destination.agent_registry.mcp_server.tool.name`, `read_only_hint`, `destructive_hint`, `destination.is_registered`, legacy `mcp.toolName` / `isReadOnly`), Agent Registry catalog model (`$0.00 Always`, up to 5,000 resources per regional gateway, `roles/agentregistry.viewer`), Semantic Governance rule (Preview VPC Policy Engine, user-intent matching ON by default, plain-English Natural Language Constraints, non-streaming model requirement, `agent_response_denial_message`, `sgpEnforcementMode: "DRY_RUN"`), and Model Armor Agent Gateway boundary (`tools/call`, `prompts/get`, tool errors vs skipped `tools/list`) was verified live against official documentation on **November 26, 2026**.

## Files in this kit

- [`access_policy.yaml`](access_policy.yaml) — Layer 1 deterministic IAM UAP V2 policy (`kestrel-egress-uap`) using `DENY` before `ALLOW` over `destination.agent_registry.mcp_server.tool.name` and `read_only_hint` (`mcp.toolName` / `isReadOnly`).
- [`registry_allowlist.json`](registry_allowlist.json) — Layer 2 Agent Registry destination allowlist (`agentregistry.googleapis.com`, `$0.00 Always`, linked to `kestrel-egress-gw`, `DENY_UNREGISTERED`) registering `kestrel-parcel-mcp`, `kestrel-billing-mcp`, and `kestrel-refund-agent`.
- [`semantic_governance_policy.yaml`](semantic_governance_policy.yaml) — Layer 3 Semantic Governance policy (`kestrel-credit-and-export-guard`) enforcing a `$50` delay-credit cap and blocking bulk customer address exports, with `user_intent_matching: ENABLED`, `streaming_supported: false`, and a safe `agent_response_denial_message` hiding the internal `$50` limit.
- [`policy_evaluator.py`](policy_evaluator.py) — Standalone stdlib Python 3 CLI (`--step access | registry | semantic | pipeline | traps | all`, `--dry-run`) evaluating all 6 canonical Kestrel calls through Layers 1 -> 2 -> 3 with `<1 ms` / `0` token short-circuit telemetry.
- [`agent-policies-card.md`](agent-policies-card.md) — One-page Exam Section `5.1` field card with the 3-layer evaluation funnel, 4-way comparison table (Access Policy CEL vs Agent Registry vs Semantic Governance vs Model Armor), verified CLI/CEL commands, and four named traps.
- [`cleanup.sh`](cleanup.sh) — `--dry-run` (default) / `--apply` teardown script removing optional lab UAP bindings/policies, Semantic Governance policy/AuthzPolicy/extension/engine, and Agent Registry services back to `$0.00/hr` idle.
- [`test_agent_policies.py`](test_agent_policies.py) — 5 unit tests verifying YAML/JSON schemas (with PyYAML parity when installed), all 6 layer verdicts and short-circuit telemetry, bulk export & dry-run enforcement, CLI display bounds, `py_compile`, `bash -n`, and file hygiene.

## Quick start (local, `$0.00`)

Works out of the box with Python 3 standard library only (no cloud project or paid API required):

```bash
# 1. Inspect Layer 1 deterministic UAP CEL access policy & run Layer 1 checks
head -n 22 access_policy.yaml
python3 policy_evaluator.py --step access

# 2. Inspect Layer 2 Agent Registry destination allowlist & block shadow MCPs
head -n 20 registry_allowlist.json
python3 policy_evaluator.py --step registry

# 3. Inspect Layer 3 Semantic Governance policy & contrast with Model Armor
cat semantic_governance_policy.yaml
python3 policy_evaluator.py --step semantic

# 4. Run the full 6-call 3-layer policy funnel scoreboard & Exam Section 5.1 traps
python3 policy_evaluator.py --step pipeline
python3 policy_evaluator.py --step traps

# 5. Review the Exam Section 5.1 quick-reference card & dry-run cleanup
cat agent-policies-card.md
./cleanup.sh --dry-run

# 6. Run all 5 unit tests (stdlib Python 3 or pytest via uv)
python3 -m unittest test_agent_policies.py -v
# Optional with PyYAML + pytest:
# uv run --with pyyaml --with pytest pytest -v test_agent_policies.py
```

## Cost & cleanup

- **Local execution cost:** `$0.00` (pure local stdlib CLI and static YAML/JSON policy specs; zero cloud resources provisioned).
- If you optionally deploy the UAP bindings, Agent Registry services, or Semantic Governance Policy Engine into your own Google Cloud project, run `./cleanup.sh --apply` afterward to remove them cleanly (`$0.00/hr` idle).

## Official documentation (verified 2026-11-26)

- **Policies Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/overview
- **IAM Unified Access Policies Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/iam-overview-uap
- **CEL Attributes for IAM UAPs:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/cel-attributes-uap
- **Configure IAM UAPs:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/configure-iam-policies-uap
- **Audit Dry-Run Policy Violations Across Controls:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/dry-run-report
- **Semantic Governance Policies Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/semantic-governance-overview
- **Configure Semantic Governance Policies:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/configure-semantic-governance
- **Best Practices for Semantic Governance Policies:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/best-practices
- **Monitor Semantic Governance Policies:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/monitor-semantic-governance
- **Agent Registry Overview:** https://docs.cloud.google.com/agent-registry/overview
- **Integrate Model Armor with Agent Gateway:** https://docs.cloud.google.com/model-armor/model-armor-agent-gateway-integration
