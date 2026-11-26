# Lesson 9.1 — The Agent Threat Model

This folder contains the local zero-dependency Python 3 threat-mapper CLI workbench, unit test suite, and Exam Sections `5.1` & `5.2` quick-reference card for **Lesson 9.1: The agent threat model** in the *Google Cloud Certified Professional Agentic Architect* course.

Every control boundary (`Model Armor` vs `Sensitive Data Protection`, `Agent Identity` vs shared service accounts, `PAB` vs `IAM Allow/Deny` vs `VPC-SC`, `2LO` vs `3LO`), Model Armor MCP inspection scope (`tools/call`, `prompts/get`, and tool execution errors sanitized; `tools/list` skipped), Agent Gateway enforcement order (`IAM UAP + PAB` -> `Agent Registry` default-deny -> `Model Armor` + `Semantic Governance`), look-alike network product distinction (`Cloud Armor`, standalone `Secure Web Proxy`, `Cloud Service Mesh`, `API Gateway`), and SAIF / OWASP mapping was verified live against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`threat_mapper.py`](threat_mapper.py) — Zero-dependency Python 3 CLI (`overview`, `matrix`, `scenarios`, `scenarios --id 1..5`, `lookalikes`, `traps`) mapping all five Kestrel Dispatch attack scenarios to layered Google Cloud controls, rejecting look-alike distractors, and summarizing all five named Module 9 exam traps.
- [`agent-threat-model-card.md`](agent-threat-model-card.md) — Concise Exam Guide Sections `5.1` & `5.2` quick-reference card covering the Threat -> Control map, Boundary Separation table, Look-Alike Disqualifier table, and all five named Module 9 exam traps.
- [`test_threat_mapper.py`](test_threat_mapper.py) — 6 stdlib `unittest` tests verifying all five threat-to-control verdicts, look-alike and exam-trap rejections, invalid scenario ID handling, output layout hygiene across all 10 CLI screens, `py_compile`, and reference card completeness.

## Quick start (local, `$0.00`)

```bash
# 1. Inspect the 5-threat scoreboard and 3-layer Indirect Prompt Injection hero trace
python3 threat_mapper.py overview

# 2. Compare all security control attachment points and boundaries side by side
python3 threat_mapper.py matrix

# 3. List all five Kestrel Dispatch attack scenarios mapped to OWASP LLM & Agentic Top 10
python3 threat_mapper.py scenarios

# 4. Walk each 3-layer defense trace and eliminated look-alike distractor (1..5)
python3 threat_mapper.py scenarios --id 1
python3 threat_mapper.py scenarios --id 2
python3 threat_mapper.py scenarios --id 3
python3 threat_mapper.py scenarios --id 4
python3 threat_mapper.py scenarios --id 5

# 5. Review the look-alike network product disqualifier table and 5 Module 9 exam traps
python3 threat_mapper.py lookalikes
python3 threat_mapper.py traps

# 6. Read the one-page Exam Sections 5.1 & 5.2 reference card
cat agent-threat-model-card.md

# 7. Run the 6 stdlib unit tests
python3 -m unittest -v test_threat_mapper.py
```

## Cost & cleanup

- **Execution cost:** `$0.00` (local Python 3 standard library only; zero cloud resources provisioned).
- No cloud cleanup is required.

## Official documentation (verified 2026-11-26)

- **Google Cloud Well-Architected Framework — Use AI securely and responsibly (SAIF):** https://docs.cloud.google.com/architecture/framework/security/use-ai-securely-and-responsibly
- **Google Secure AI Framework (SAIF):** https://safety.google/cybersecurity-advancements/saif/
- **OWASP Top 10 for LLM Applications:** https://owasp.org/www-project-top-10-for-large-language-model-applications/
- **OWASP Top 10 for Agentic Applications (2026):** https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/
- **Model Armor Overview:** https://docs.cloud.google.com/model-armor/overview
- **Model Armor MCP Integration:** https://docs.cloud.google.com/model-armor/model-armor-mcp-google-cloud-integration
- **Sensitive Data Protection Overview:** https://docs.cloud.google.com/sensitive-data-protection/docs/sensitive-data-protection-overview
- **Agent Gateway Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/agent-gateway-overview
- **Agent Registry Overview:** https://docs.cloud.google.com/agent-registry/overview
- **Agent Identity Overview:** https://docs.cloud.google.com/iam/docs/agent-identity-overview
- **Compare Agent Identity and Service Accounts:** https://docs.cloud.google.com/iam/docs/compare-agent-identity-service-accounts
- **Auth Manager Overview (2LO / 3LO):** https://docs.cloud.google.com/iam/docs/auth-manager-overview
- **Principal Access Boundary (PAB) Policies:** https://docs.cloud.google.com/iam/docs/principal-access-boundary-policies
- **IAM Deny Policies Overview:** https://docs.cloud.google.com/iam/docs/deny-overview
- **VPC Service Controls Overview:** https://docs.cloud.google.com/vpc-service-controls/docs/overview
- **Cloud Armor Overview:** https://docs.cloud.google.com/armor/docs/cloud-armor-overview
- **Secure Web Proxy Overview:** https://docs.cloud.google.com/secure-web-proxy/docs/overview
- **Cloud Service Mesh Overview:** https://docs.cloud.google.com/service-mesh/docs/overview
- **API Gateway Overview:** https://docs.cloud.google.com/api-gateway/docs/about-api-gateway
- **Agent Development Kit (ADK) — Safety & Tool Confirmation:** https://adk.dev/safety/index.md
