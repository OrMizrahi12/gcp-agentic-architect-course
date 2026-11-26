# Lesson 4.2 — Model Garden: Managed, Partner, Open & Self-Deployed Models

This folder contains the local decision workbench, unit tests, and exam reference matrix for **Lesson 4.2: Model Garden selection** (Exam Section **3.1**) in the *Google Cloud Certified Professional Agentic Architect* course.

All pricing, catalog entries, IAM roles, org policy constraints, and Free Trial exclusions were verified against official public Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`model_garden_decision_workbench.py`](model_garden_decision_workbench.py) — Zero-dependency Python 3.12 CLI that calculates pay-per-token MaaS vs. dedicated 24/7 L4 GPU & Cloud Run GPU break-even math, compares single-frontier vs. 85/15 small-to-large model routing, evaluates all four Kestrel Couriers scenarios across four axes, and prints the four named Section 3.1 exam traps.
- [`test_workbench.py`](test_workbench.py) — Unit tests verifying break-even crossover math, 73.4% routing savings, scenario verdicts, and CLI output formatting.
- [`model-garden-decision-matrix.md`](model-garden-decision-matrix.md) — Exam-ready comparison matrix covering Model Garden's three deployment categories, small vs. large model routing, central Org Policy governance (`vertexai.allowedModels`, `vertexai.allowedPartnerModelFeatures`, `constraints/gcp.restrictEndpointUsage`), and the four named Section 3.1 exam traps.

## Quick start (local, zero cloud spend)

```bash
python3 model_garden_decision_workbench.py overview
python3 model_garden_decision_workbench.py breakeven --requests 50000
python3 model_garden_decision_workbench.py breakeven --requests 2500000
python3 model_garden_decision_workbench.py routing
python3 model_garden_decision_workbench.py scenarios
python3 model_garden_decision_workbench.py scenarios --id 3
python3 model_garden_decision_workbench.py traps
python3 -m unittest -v
```

## Official Google Cloud documentation (verified 2026-11-26)

- **Overview of Model Garden:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/model-garden/explore-models
- **Google models (first-party managed):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/google-models
- **Partner models for MaaS:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/partner-models/use-partner-models
- **Open models for MaaS:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/maas/use-open-models
- **Anthropic's Claude on Google Cloud:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/partner-models/claude
- **Open models overview (MaaS vs. self-deployed & prebuilt containers):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/open-models/choose-serving-option
- **Overview of self-deployed models:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/model-garden/self-deployed-models
- **Control access to Model Garden models (Org Policies):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/control-model-access
- **VPC Service Controls & CMEK on Agent Platform:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/machine-learning/general/vpc-service-controls
- **Choose your agentic AI architecture components (Model routing & runtime):** https://docs.cloud.google.com/architecture/choose-agentic-ai-architecture-components
- **Model Garden pricing:** https://cloud.google.com/model-garden/pricing
- **Agent Platform prediction pricing:** https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
- **Cloud Run GPU pricing:** https://cloud.google.com/run/pricing
- **Google Cloud Free Program exclusions:** https://docs.cloud.google.com/free/docs/free-cloud-features
