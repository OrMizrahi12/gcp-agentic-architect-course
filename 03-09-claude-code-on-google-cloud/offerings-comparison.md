# Claude Code on Google Cloud — Offerings & Exam Card (Verified 2026-11-26)

## 1. Two Google Cloud Offerings for Claude Code

| Dimension | Google-managed (Agent Platform) | Anthropic-managed (Claude on GCP) |
|---|---|---|
| Operator | Google Cloud (sole processor) | Anthropic (GCP IAM + billing layer) |
| API host | `aiplatform.googleapis.com` | `claude.googleapis.com` |
| Services | `aiplatform.googleapis.com` + Model Garden entitlement | `claude.googleapis.com` + Marketplace service + Claude org |
| Env flag | `CLAUDE_CODE_USE_VERTEX=1` | `CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1` |
| Required | `ANTHROPIC_VERTEX_PROJECT_ID`, `CLOUD_ML_REGION` | `ANTHROPIC_GOOGLE_CLOUD_PROJECT`, `ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID` |
| IAM role | `roles/aiplatform.user` (`aiplatform.endpoints.predict`) | `roles/claude.user` (`roles/claude.admin` for Console) |
| Boundary | VPC-SC, CMEK, EU/US residency, FedRAMP High, Model Armor | Anthropic infra; `inference_geo`; ZDR/CMEK on request |
| Features | Agent Platform release cycle, BigQuery, Agent Runtime | Day-1 models/betas, Files API, Managed Agents, Console |
| Billing | Agent Platform PAYG / Provisioned Throughput | Marketplace CCUs ($0.01/CCU; GCP commit drawdown) |
| Quotas | Google Cloud quotas | Anthropic rate limits (Claude Console) |
| Pre-4.6 ID | `@YYYYMMDD` (`claude-haiku-4-5@20251001`) | `-YYYYMMDD` (`claude-haiku-4-5-20251001`) |
| 4.6+ ID | Dateless snapshot (`claude-sonnet-5-5`) | Dateless snapshot (`claude-sonnet-5-5`) |

## 2. Claude Code on Google Cloud vs. Google Antigravity

| Need | Choose | Why |
|---|---|---|
| Existing Claude Code team + GCP IAM / VPC-SC / Cloud Billing | Claude Code on Agent Platform | Keeps team CLI, `CLAUDE.md`, `.claude/skills/`, `.mcp.json` inside GCP boundary |
| Native Google IDE/App/CLI/SDK + Gemini + Skill Registry + Agents CLI | Google Antigravity | First-party multi-surface harness (`AGENTS.md`, `.agents/skills/`, `.agents/mcp_config.json`) |
| Day-1 Claude features (Files API, Managed Agents) + GCP IAM/bill | Claude Code (Anthropic-managed) | Runs on Anthropic API (`claude.googleapis.com`) billed via GCP Marketplace CCUs |

## 3. Named Exam Traps (Section 2.1)

1. **Unpinned defaults + regional 404 trap:** Unpinned Agent Platform defaults
   to `claude-opus-5-5` (2x Sonnet 5.5 cost) and `claude-sonnet-4-5@20250929`
   (deprecated 2026-09-29, shutdown 2026-11-30). Single-region endpoints like
   `us-east5` serve Claude 4.6 and earlier ONLY — Claude 5+ requires `global`,
   `us`, or `eu` (with a +10% premium on multi-region/regional endpoints).
2. **Mixing the two GCP offerings:** `CLAUDE_CODE_USE_VERTEX=1` with
   `roles/claude.user` fails, and Anthropic-managed (`claude.googleapis.com`)
   does NOT keep inference inside Google Cloud's sole-processor VPC-SC /
   FedRAMP High boundary — choose Google-managed Agent Platform for that.
3. **Free Trial $300 credit trap:** Free Trial credit cannot pay for partner
   MaaS models or Marketplace (and after 2026-11-16 excludes Gemini / Agent
   Platform too). Enablement is per-project Marketplace entitlement; `gcloud
   ai model-garden models list` only lists the public catalog.
