# Model Armor Reference Card — Exam Sections 5.1 & 5.2 (L9.7)

Checked against official Google Cloud docs: 2026-11-26.

## 1. Templates vs Floor Settings

| Dimension | Model Armor Template | Floor Settings |
|---|---|---|
| Scope | Project + Region / Multi-reg | Org, Folder, Project (global) |
| Endpoint | modelarmor.LOC.rep.google.. | modelarmor.googleapis.com |
| Console UI | Project console + API/CLI | Project UI; Org/Fld API only |
| Purpose | App prompt/response rules | Non-bypassable org baseline |
| Conformance | Must meet/exceed floor | Rejects weaker template edits |
| SDP check | Basic inspect / Adv de-id | Does NOT check SDP conformance |
| Inline svc | REST, Svc Ext, GE, Runtime | Project-only: Vertex & MCP |
| Admin IAM | roles/modelarmor.admin | modelarmor.floorSettingsAdmin |
| Caller IAM | roles/modelarmor.user | modelarmor.floorSettingsViewer |

Rule: A project template CANNOT relax an active org/folder floor.
Strictest threshold wins: LOW_AND_ABOVE > MEDIUM_AND_ABOVE > HIGH.

## 2. All 5 Filters, Limits & Pricing

| Filter | Config / Mode | Verified Limit / Nuance |
|---|---|---|
| PI & Jailbreak | LOW / MEDIUM / HIGH | < 3 words -> NO_MATCH; 65k tok |
| Malicious URI | ENABLED / DISABLED | First 256 URLs per payload |
| Responsible AI | Hate/Har/Sex/Dangerous | 65,536 tok; default HIGH (tpl) |
| SDP (PII) | Basic (insp) / Adv (de-id) | 0.5 MB (~130k tok); same reg |
| CSAM | Default ON at HIGH | API-only config; 65,536 tok |

Modes: INSPECT_ONLY (logs only; needs Cloud Logging!) vs INSPECT_AND_BLOCK.
Limits: Single-turn stateless; NO Base64/hex/URL decoding; no audio/video;
4 MB max file/image; files < 69 B rejected; VPC needs PSC for regional EP.
Pricing: 2M tokens/mo free tier, then $0.10 / 1M tokens (SDP inside MA $0).

## 3. Model Armor vs Sensitive Data Protection (SDP)

| Need | Choose | Why |
|---|---|---|
| Prompt/reply screening | Model Armor | PI, URIs, RAI, CSAM + SDP |
| Redact PII in transit | MA + Adv SDP | Same-region insp + deid tpl |
| BigQuery/GCS at rest | Standalone SDP | Discovery & profiling stores |
| GE ingestion policy | SDP (ingest) | MA screens serving path only |

## 4. Four Named Exam Traps (Sections 5.1 & 5.2)

1. Project template for org-wide floor -> WRONG: use Org/Folder Floor
   Settings (roles/modelarmor.floorSettingsAdmin) so teams cannot relax it.
2. Assuming INSPECT_ONLY blocks attacks -> WRONG: INSPECT_ONLY logs to
   Cloud Logging (SanitizeOperationLogEntry) and lets traffic pass.
3. Picking Model Armor to scan BigQuery/GCS at rest -> WRONG: use SDP
   discovery/profiling; Model Armor is stateless serving-path screening.
4. Trusting Model Armor alone on Base64 or multi-turn splits -> WRONG:
   Model Armor is single-turn and does not decode Base64; pair with Agent
   Gateway, Semantic Governance, PAB, and HITL approvals.
