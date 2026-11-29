# Lesson 9.9 — Sensitive Data Protection

This folder contains the standalone Kestrel Couriers Sensitive Data Protection (Cloud DLP) and Model Armor Advanced SDP workbench, regional Inspect and De-identify Template JSON specs, Model Armor Advanced SDP attachment JSON spec, dry-run setup and cleanup scripts, Exam Sections `5.1` & `5.2` quick-reference card, and automated 7-test suite for **Lesson 9.9: Sensitive Data Protection** in the *Google Cloud Certified Professional Agentic Architect* course.

Every Google Cloud Sensitive Data Protection (`dlp.googleapis.com`) schema (`infoTypes`, custom regex `customInfoTypes`, `minLikelihood`, `includeQuote: false`, `ruleSet` exclusion rules, `redactConfig`, `replaceWithInfoTypeConfig`, `characterMaskConfig`, `cryptoDeterministicConfig` AES-SIV with Cloud KMS wrapped key and `surrogateInfoType`, `reidentify`), Model Armor Advanced SDP rule (same-region requirement between Model Armor and SDP templates, infoType intersection rule, cross-project P4SA `roles/dlp.user` + `roles/dlp.reader`, API/Gateway inline `deidentifyResult.data.text` vs Gemini Enterprise blocking under `INSPECT_AND_BLOCK` vs `INSPECT_ONLY` logging), standalone SDP data-at-rest profiling/ingestion scope, and pricing tier (`$0.00/hr` idle templates; `1 GiB/mo` free Content API) was verified live against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`inspect_template.json`](inspect_template.json) — Regional Cloud DLP v2 Inspect Template (`k-in`) combining built-in PII detectors (`EMAIL_ADDRESS`, `PHONE_NUMBER`, `CREDIT_CARD_NUMBER`, `US_SOCIAL_SECURITY_NUMBER`), custom regex detectors (`KESTREL_INTERNAL_TOKEN` `KST-[A-Z0-9]{8}` and `KESTREL_RECIPIENT_ID` `RCP-[0-9]{6}`), `minLikelihood: LIKELY`, `includeQuote: false`, and an exclusion `ruleSet` ignoring `support@example.org`.
- [`deidentify_template.json`](deidentify_template.json) — Regional Cloud DLP v2 De-identify Template (`k-de`) combining partial card masking (`characterMaskConfig` preserving last 4 digits `************4242`), `replaceWithInfoTypeConfig` for SSN/email/phone/internal token, and reversible Cloud KMS AES-SIV tokenization (`cryptoDeterministicConfig` with `KESTREL_RECIPIENT_TOKEN` surrogate).
- [`model_armor_advanced_sdp.json`](model_armor_advanced_sdp.json) — Regional Model Armor v1 Template attaching same-region `us-central1` SDP Inspect and De-identify Templates via `filterConfig.sdpSettings.advancedConfig` alongside Prompt Injection and Malicious URI filters (`INSPECT_AND_BLOCK` + audit logging).
- [`setup_sdp.sh`](setup_sdp.sh) — `--dry-run` (default) / `--apply` workflow enabling `dlp.googleapis.com` and `modelarmor.googleapis.com`, creating regional SDP Inspect and De-identify Templates, granting cross-project Model Armor P4SA `roles/dlp.user` and `roles/dlp.reader`, and creating the regional Model Armor Advanced SDP template.
- [`sdp_lab.py`](sdp_lab.py) — Zero-dependency Python 3 CLI (`--step inspect | deid | token | model-armor | traps | hero | all`) running over synthetic RFC-2606 Kestrel support fixtures (`alice.patel@example.com`, `support@example.org`, `4111-1111-1111-4242`, `123-45-6789`, `KST-AB12CD34`, `RCP-482910`).
- [`sdp-model-armor-card.md`](sdp-model-armor-card.md) — One-page Exam Sections `5.1` & `5.2` quick-reference card comparing Model Armor Basic SDP, Model Armor Advanced SDP, and Standalone SDP, all four de-identification primitives, the regional/IAM checklist, and four named exam traps.
- [`cleanup.sh`](cleanup.sh) — `--dry-run` (default) / `--apply` teardown script deleting the Model Armor template first, then the SDP De-identify and Inspect Templates (`$0.00/hr` idle).
- [`test_sdp_lab.py`](test_sdp_lab.py) — 7 automated unit tests validating all three JSON specs and the Model Armor infoType intersection invariant, inspection recall and exclusion ruleset, partial card masking (`************4242`) and infoType replacement, deterministic multi-turn tokenization and authorized vs denied `reidentify`, cross-region `us-east1` rejection vs `us-central1` pass, shell syntax and dry-run output, terminal width bounds, and file hygiene.

## Quick start (local, `$0.00`)

Works out of the box with Python 3 standard library only (no cloud project or paid API required):

```bash
# 1. Test Inspect Template: built-in PII + custom regex + support@example.org exclusion
python3 sdp_lab.py --step inspect

# 2. Test De-identify Template: keep last-4 digits (************4242) & replace SSN/token
python3 sdp_lab.py --step deid

# 3. Test deterministic AES-SIV tokenization across 2 chat turns + KMS reidentify
python3 sdp_lab.py --step token

# 4. Verify Model Armor Advanced SDP intersection, region match, P4SA IAM & surfaces
python3 sdp_lab.py --step model-armor

# 5. Review the four Exam Sections 5.1 & 5.2 traps
python3 sdp_lab.py --step traps

# 6. View the inline scrubbed hero ticket summary
python3 sdp_lab.py --step hero

# 7. Preview exact regional setup & teardown commands (--dry-run, $0.00/hr)
bash setup_sdp.sh --dry-run
bash cleanup.sh --dry-run

# 8. Review the Exam Sections 5.1 & 5.2 reference card
cat sdp-model-armor-card.md

# 9. Run the unit tests (stdlib unittest or pytest via uv)
python3 -B -m unittest discover -v
uv run --with pytest pytest -q
```

## Cost & cleanup

- **Local execution cost:** `$0.00` (pure local stdlib Python CLI and static JSON policy specs; zero cloud resources provisioned).
- **Google Cloud SDP pricing (verified 2026-11-26):** Inspect and De-identify Templates cost **`$0.00/hr` idle**. Content API (`content.inspect`, `content.deidentify`, `content.reidentify`) includes **`1 GiB/month` free**, then `$3.00/GiB` inspected and `$2.00/GiB` transformed (`redactConfig` and `replaceWithInfoTypeConfig` incur `$0` transformation bytes when inspection is configured). Storage jobs include `1 GiB/month` free, then `$1.00/GiB` inspect + `$1.00/GiB` transform. Discovery data profiles are `$0.03/GB` (3 TB cap per table or bucket).
- If you optionally run `bash setup_sdp.sh --apply` against your own Google Cloud project, run `bash cleanup.sh --apply` afterward to delete the Model Armor template first and then both SDP templates (`$0.00/hr` idle).

## Official documentation (verified 2026-11-26)

- **Sensitive Data Protection Overview:** https://docs.cloud.google.com/sensitive-data-protection/docs/sensitive-data-protection-overview
- **Creating Inspect Templates:** https://docs.cloud.google.com/sensitive-data-protection/docs/creating-templates-inspect
- **Creating De-identify Templates:** https://docs.cloud.google.com/sensitive-data-protection/docs/creating-templates-deid
- **Pseudonymization & Re-identification:** https://docs.cloud.google.com/sensitive-data-protection/docs/pseudonymization
- **De-identification Transformations Reference:** https://docs.cloud.google.com/sensitive-data-protection/docs/transformations-reference
- **Data Profiles (Discovery):** https://docs.cloud.google.com/sensitive-data-protection/docs/data-profiles
- **Gemini Enterprise — Protect Sensitive Data (Content Policies):** https://docs.cloud.google.com/gemini/enterprise/docs/protect-sensitive-data
- **Model Armor Overview:** https://docs.cloud.google.com/model-armor/overview
- **Model Armor — Sanitize Prompts and Responses (Basic & Advanced SDP):** https://docs.cloud.google.com/model-armor/sanitize-prompts-responses
- **Model Armor — Access Control & IAM Roles:** https://docs.cloud.google.com/model-armor/access-control/roles-permissions
- **Model Armor — Gemini Enterprise Integration:** https://docs.cloud.google.com/model-armor/model-armor-gemini-enterprise-integration
- **Sensitive Data Protection Pricing:** https://cloud.google.com/sensitive-data-protection/pricing
