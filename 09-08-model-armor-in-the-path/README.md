# Lesson 9.8 — Model Armor in the Path: Gemini Enterprise, the Gateway, MCP Servers and ADK

This folder contains the standalone Kestrel Couriers Model Armor integration-path workbench, ADK `2.15.1` guardrail plugin (`App(plugins=[...])`), Exam Sections `5.1` & `5.2` quick-reference card, dry-run cleanup script, and automated 7-test suite for **Lesson 9.8: Model Armor in the path: Gemini Enterprise, the gateway, MCP servers and ADK** in the *Google Cloud Certified Professional Agentic Architect* course.

Every Model Armor integration contract (Gemini Enterprise zero-code multi-region attachment and PDF/image coverage, Agent Gateway Client-to-Agent ingress and Agent-to-Anywhere egress, Vertex AI `generateContent`, Apigee XML policies, Service Extensions, Google Cloud MCP `GOOGLE_MCP_SERVER` floor settings and exact MCP Sanitization Boundary, plus live `google-adk==2.15.1` `ModelArmorPlugin` registered on `App(plugins=[...])`) was verified against official Google Cloud and ADK documentation on **November 26, 2026**.

## Files in this kit

- [`adk_model_armor_plugin.py`](adk_model_armor_plugin.py) — ADK `2.15.1` `ModelArmorGuardPlugin(BasePlugin)` wired via `App(plugins=[...])` (avoiding deprecated `Runner(plugins=...)`), covering `before_model_callback`, `after_tool_callback` (screening internal Python parcel notes pre-LLM), and `after_model_callback` (in-place SDP SSN masking), with same-region template validation, `to_adk_config()` conversion, deterministic `$0.00` offline screener, and optional live `LiveModelArmorScreener` (`google-cloud-modelarmor`).
- [`integration_path_lab.py`](integration_path_lab.py) — Zero-dependency Python 3 CLI (`--step overview | matrix | mcp-gap | adk-plugin | scenarios [--id 1..4] | traps | all`) demonstrating all four integration points side by side, the 5-probe MCP Sanitization Boundary proof, the 3-hook ADK `2.15.1` plugin proof (`KES-4082` blocked pre-LLM, SSN redacted), four Exam Sections `5.1`/`5.2` placement scenarios, and four named placement traps.
- [`model-armor-paths-card.md`](model-armor-paths-card.md) — One-page Exam Sections `5.1` & `5.2` field card summarizing Can Do / Cannot Do / Code Change / Region Rules across all four integration points, fast placement rules, and four named traps.
- [`cleanup.sh`](cleanup.sh) — `--dry-run` (default) / `--apply --project PROJECT_ID` teardown script printing/removing optional `GOOGLE_MCP_SERVER` and `AI_PLATFORM` project floor integrations and confirming `$0.00/hr` idle cloud spend.
- [`test_model_armor_paths.py`](test_model_armor_paths.py) — 7 unit tests validating same-region template enforcement, offline 3-hook ADK verdicts, live `google-adk==2.15.1` `App(plugins=[...])` + `Runner(app=app, ...)` execution with zero `DeprecationWarning`s, all 5 MCP boundary probes, all 4 placement scenarios, CLI width/row bounds (`<= 76×24`), shell syntax & dry-run output, and file hygiene.

## Quick start (local, `$0.00`)

Works out of the box with Python 3 standard library only (no Google Cloud project or paid API required):

```bash
# 1. Compare all 4 integration points & blind spots side by side
python3 integration_path_lab.py --step matrix

# 2. Prove the exact MCP Sanitization Boundary (5 probes)
python3 integration_path_lab.py --step mcp-gap

# 3. Prove ADK 2.15.1 App(plugins=[...]) 3-hook screening & SSN redaction
python3 integration_path_lab.py --step adk-plugin

# 4. Walk through all 4 Exam Section 5.1/5.2 placement scenarios
python3 integration_path_lab.py --step scenarios
python3 integration_path_lab.py --step scenarios --id 1
python3 integration_path_lab.py --step scenarios --id 2
python3 integration_path_lab.py --step scenarios --id 3
python3 integration_path_lab.py --step scenarios --id 4

# 5. Review the 4 named placement traps & quick-reference card
python3 integration_path_lab.py --step traps
cat model-armor-paths-card.md

# 6. Print the full Kestrel Dispatch 4-point scoreboard
python3 integration_path_lab.py --step overview

# 7. Preview the dry-run cleanup check ($0.00/hr idle)
bash cleanup.sh --dry-run

# 8. Run the automated test suite (stdlib Python 3, or full 7/7 with live ADK 2.15.1 via uv)
python3 -B -m unittest discover -v
# Optional with live google-adk==2.15.1 App(plugins=[...]) verification (7/7):
uv run --with "google-adk==2.15.1" --with pytest pytest -v
```

## Cost & cleanup

- **Local execution cost:** `$0.00` (pure local stdlib CLI and offline screener; zero cloud resources provisioned).
- If you optionally enabled project-level `GOOGLE_MCP_SERVER` or `AI_PLATFORM` Model Armor floor settings in your own Google Cloud project, run `bash cleanup.sh --apply --project YOUR_PROJECT_ID` afterward to remove them (`$0.00/hr` idle).

## Official documentation (verified 2026-11-26)

- **Model Armor Integrations Overview:** https://docs.cloud.google.com/model-armor/integrations
- **Model Armor with Gemini Enterprise:** https://docs.cloud.google.com/model-armor/model-armor-gemini-enterprise-integration
- **Enable Model Armor in Gemini Enterprise:** https://docs.cloud.google.com/gemini/enterprise/docs/enable-model-armor
- **Model Armor with Agent Gateway:** https://docs.cloud.google.com/model-armor/model-armor-agent-gateway-integration
- **Agent Gateway Overview:** https://docs.cloud.google.com/agent-builder/govern/gateways/agent-gateway-overview
- **Model Armor with Vertex AI:** https://docs.cloud.google.com/model-armor/model-armor-vertex-integration
- **Model Armor with Apigee:** https://docs.cloud.google.com/model-armor/model-armor-apigee-integration
- **Model Armor with Service Extensions:** https://docs.cloud.google.com/model-armor/model-armor-networking-integration
- **Model Armor with Google & Google Cloud MCP Servers:** https://docs.cloud.google.com/model-armor/model-armor-mcp-google-cloud-integration
- **ADK Model Armor Integration:** https://adk.dev/integrations/model-armor/
