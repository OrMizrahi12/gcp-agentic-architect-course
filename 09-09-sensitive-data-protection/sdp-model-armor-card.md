# Exam Card: Sensitive Data Protection & Model Armor (Sec 5.1 & 5.2)

## 1. Three SDP Modes Compared (Verified 2026-11-26)

| Dimension | Model Armor Basic | Model Armor Adv. | Standalone SDP |
|---|---|---|---|
| Path | Serving (inline) | Serving (inline) | Rest / Ingestion |
| Config | `basicConfig` | `advancedConfig` | `dlp.googleapis` |
| InfoTypes | Fixed 5 (+2 US) | Built-in + Custom | Built-in + Custom |
| De-id | Inspect ONLY | Inspect + De-id* | Inspect + De-id |
| Region | Regional REP | Same region req. | Regional/Global |
| Targets | Prompts/Replies | Prompts/Replies | BQ/GCS/SQL/RAG |

*Gemini Enterprise blocks on SDP match instead of returning masked text.

## 2. Four De-identification Primitives

| Primitive | Config Key | Revers.? | Best Agent Use |
|---|---|---|---|
| Redact | `redactConfig` | No | Strip secrets |
| Replace | `replaceWithInfoTypeConfig` | No | Keep LLM context |
| Mask | `characterMaskConfig` | No | Keep last-4 card |
| Tokenize | `cryptoDeterministicConfig` | Yes** | Multi-turn join |

**AES-SIV + Cloud KMS wrapped key + `surrogateInfoType` + `reidentify`.
Use `cryptoReplaceFfxFpeConfig` only when length/charset must stay fixed.

## 3. IAM & Regional Attachment Checklist

- **Same region REQUIRED:** Model Armor template (`us-central1`) MUST
  reference `us-central1` SDP Inspect and De-identify templates.
- **Intersection rule:** Model Armor de-identifies ONLY infoTypes listed
  in BOTH the Inspect template AND the De-identify template.
- **Same project IAM:** Google-managed `roles/modelarmor.serviceAgent`
  already carries `dlp.inspectTemplates.get` & `dlp.deidentifyTemplates.*`.
- **Cross-project IAM:** Grant Model Armor P4SA (`service-NUM@gcp-sa-...`)
  BOTH `roles/dlp.user` AND `roles/dlp.reader` on the SDP template project.
- **Pricing:** Templates cost `$0.00/hr` idle. Content API gives 1 GiB/mo
  free, then `$3/GiB` inspect + `$2/GiB` transform (redact/replace free).

## 4. Four Named Exam Traps (Section 5.1 & 5.2)

1. **Basic SDP for custom tokens/masking:** Basic SDP only inspects fixed
   infoTypes; custom regex or KMS tokenization requires Advanced SDP.
2. **Cross-region template mismatch:** Attaching a `us-east1` SDP template
   to a `us-central1` Model Armor template fails; regions MUST match.
3. **Model Armor for BigQuery/GCS at rest:** Model Armor screens live
   prompts/responses; use standalone SDP for storage, RAG & eval sets.
4. **Irreversible redaction for correlation:** Deleting PII breaks
   multi-turn joins; use `cryptoDeterministicConfig` + KMS + `reidentify`.
