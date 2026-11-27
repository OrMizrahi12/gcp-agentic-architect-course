# Lesson 1.6 — Set Up Your Lab

This folder contains the standalone starter kit for **Lesson 1.6: Set up your lab** in the *Google Cloud Certified Professional Agentic Architect* course.

## Files in this kit

- [`cleanup.sh`](cleanup.sh) — Reusable, idempotent post-lab teardown script covering all 7 idle-billing Google Cloud resource categories (Cloud Run services, Agent Runtime `reasoningEngines`, model endpoints, Vector Search index endpoints and indexes, GKE clusters, Cloud Workstations clusters, and Cloud SQL / Memorystore Redis). Defaults safely to `--dry-run`; pass `--delete` to tear down active resources.
- [`lab-setup-commands.md`](lab-setup-commands.md) — Ordered copy-paste setup reference (`gcloud` CLI, dedicated lab project, safe CLI billing link, 8 foundational APIs, 50% / 80% / 100% alerts-only budget, `uv` + Python 3.12 + `google-adk`, Application Default Credentials + quota project, local `.env` variables, and L1.6 exam-facts card).

## Quick start

```bash
mkdir -p ~/kestrel-lab/scripts
cp cleanup.sh ~/kestrel-lab/scripts/cleanup.sh
chmod +x ~/kestrel-lab/scripts/cleanup.sh

# Dry run (read-only) after any Build lesson:
~/kestrel-lab/scripts/cleanup.sh --dry-run

# Teardown active idle resources:
~/kestrel-lab/scripts/cleanup.sh --delete
```

## Official references (verified 2026-11-25)

- **Install Google Cloud CLI (`gcloud`):** https://cloud.google.com/sdk/docs/install
- **`gcloud projects create`:** https://cloud.google.com/sdk/gcloud/reference/projects/create
- **`gcloud billing projects link`:** https://cloud.google.com/sdk/gcloud/reference/billing/projects/link
- **`gcloud services enable`:** https://cloud.google.com/sdk/gcloud/reference/services/enable
- **`gcloud billing budgets create`:** https://cloud.google.com/sdk/gcloud/reference/billing/budgets/create
- **Cloud Billing Budgets overview:** https://cloud.google.com/billing/docs/how-to/budgets
- **Application Default Credentials (ADC):** https://cloud.google.com/docs/authentication/provide-credentials-adc
- **`gcloud auth application-default set-quota-project`:** https://cloud.google.com/sdk/gcloud/reference/auth/application-default/set-quota-project
- **Astral `uv` installation:** https://docs.astral.sh/uv/getting-started/installation/
- **Agent Development Kit (ADK) installation:** https://adk.dev/get-started/installation/
- **Manage deployed Agent Runtime instances:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/manage-deployed-agents
