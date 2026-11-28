# Lesson 9.7 — Model Armor: Templates, Filters and Floor Settings

This folder contains the standalone Kestrel Couriers Model Armor policy and conformance workbench, regional prompt/response template JSON specs, global organization floor-setting JSON spec, dry-run `gcloud` setup and cleanup scripts, Exam Sections `5.1` & `5.2` quick-reference card, and automated 9-test suite for **Lesson 9.7: Model Armor: templates, filters and floor settings** in the *Google Cloud Certified Professional Agentic Architect* course.

Every Google Cloud Model Armor endpoint rule (`modelarmor.<LOCATION>.rep.googleapis.com` for regional templates/sanitization vs global `modelarmor.googleapis.com` for Floor Settings; Private Service Connect requirement inside a VPC or VPC Service Controls perimeter), IAM role separation (`roles/modelarmor.admin`, `.user`, `.viewer`, `.floorSettingsAdmin`), filter behavior (Prompt Injection & Jailbreak, Malicious URI, Responsible AI, Basic vs Advanced Sensitive Data Protection, default-on `HIGH` CSAM), enforcement mode (`INSPECT_ONLY` with Cloud Logging `SanitizeOperationLogEntry` vs `INSPECT_AND_BLOCK`), Floor Settings conformance & project-only inline enforcement (`AI_PLATFORM`, `GOOGLE_MCP_SERVER`), pricing tier (`2M` free tokens/month, `$0.10/1M` over, `$0` extra for inline SDP), and system limit (`< 3` words, `256` URLs, `65,536` buffered tokens, `0.5 MB` SDP, single-turn stateless, no Base64 decoding) was verified live against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`prompt_template.json`](prompt_template.json) — Regional `kestrel-prompt-guard` Model Armor template (`PI=MEDIUM_AND_ABOVE`, Malicious URI, Responsible AI, Basic SDP inspect-only, default-on `HIGH` CSAM, `INSPECT_AND_BLOCK`, multi-language detection).
- [`response_template.json`](response_template.json) — Regional `kestrel-response-guard` Model Armor template (Responsible AI, Malicious URI, Advanced SDP same-region inspect + de-identify redaction templates, default-on `HIGH` CSAM, `INSPECT_AND_BLOCK`).
- [`org_floor_setting.json`](org_floor_setting.json) — Global Organization Floor Setting (`organizations/361934874045/locations/global/floorSetting`, `enableFloorSettingEnforcement: true`, `PI=LOW_AND_ABOVE`, `DANGEROUS=LOW_AND_ABOVE`, omitting project-only `integratedServices`).
- [`setup_model_armor.sh`](setup_model_armor.sh) — `--dry-run` (default) / `--apply` `gcloud` workflow setting `api_endpoint_overrides/modelarmor` to the regional host for template creation and sanitization, then switching to the global host for organization and project floor settings.
- [`model_armor_lab.py`](model_armor_lab.py) — Zero-dependency Python 3 CLI (`--step overview | templates | filters | floor | edge-cases | all`) demonstrating decoupled templates, all 6 Kestrel filter verdicts, `INSPECT_ONLY` audit behavior, Org Floor strictest-wins override against relaxed `PI=HIGH` and `PI=DISABLED` templates, and all 5 documented edge cases.
- [`model-armor-card.md`](model-armor-card.md) — One-page Exam Sections `5.1` & `5.2` field card summarizing Templates vs Floor Settings, all five filters/limits/pricing, Model Armor vs standalone SDP, and four named exam traps.
- [`cleanup.sh`](cleanup.sh) — `--dry-run` (default) / `--apply` teardown script removing both regional templates, disabling test project/org floor settings, and confirming `$0.00/hr` idle cloud spend.
- [`test_model_armor_lab.py`](test_model_armor_lab.py) — 9 unit tests validating all three JSON specs (plus live `google-cloud-modelarmor` protobuf parsing when installed), all six Kestrel filter verdicts, `INSPECT_ONLY` audit logging, Org Floor strictest-wins conformance & SDP non-conformance, all five documented edge cases, shell syntax & dry-run output, terminal width bounds, and file hygiene.

## Quick start (local, `$0.00`)

Works out of the box with Python 3 standard library only (no cloud project or paid API required):

```bash
# 1. Step 1: Compare decoupled prompt/response templates, org floor & IAM roles
python3 model_armor_lab.py --step templates

# 2. Preview exact regional & global gcloud commands (--dry-run)
./setup_model_armor.sh --dry-run

# 3. Step 2: Test all 5 filter families across 6 Kestrel payloads + INSPECT_ONLY
python3 model_armor_lab.py --step filters

# 4. Step 3: Prove Org Floor rejects PI=HIGH & PI=DISABLED relaxations
python3 model_armor_lab.py --step floor

# 5. Step 4: Verify all 5 documented limits & bypass edge cases
python3 model_armor_lab.py --step edge-cases

# 6. Print the full Kestrel Dispatch Model Armor scoreboard
python3 model_armor_lab.py --step overview

# 7. Review the Exam Sections 5.1 & 5.2 quick-reference card
cat model-armor-card.md

# 8. Preview the dry-run cleanup check ($0.00/hr idle)
./cleanup.sh --dry-run

# 9. Run the unit tests (stdlib Python 3, or full 9/9 with SDK proto check via uv)
python3 -m unittest test_model_armor_lab.py -v
# Optional with real google-cloud-modelarmor protobuf validation (9/9):
# uv run --with google-cloud-modelarmor --with pytest pytest -v test_model_armor_lab.py
```

## Cost & cleanup

- **Local execution cost:** `$0.00` (pure local stdlib CLI and static JSON policy specs; zero cloud resources provisioned).
- **Standalone Model Armor pricing (verified 2026-11-26):** Free tier up to `2M` tokens/month, then `$0.10` per additional `1M` tokens, with `$0` extra charge for Sensitive Data Protection enabled inside Model Armor.
- If you optionally run `./setup_model_armor.sh --apply` against your own Google Cloud project/organization, run `./cleanup.sh --apply` afterward to delete both regional templates and disable test floor settings (`$0.00/hr` idle).

## Official documentation (verified 2026-11-26)

- **Model Armor Overview:** https://docs.cloud.google.com/model-armor/overview
- **Create and Manage Templates:** https://docs.cloud.google.com/model-armor/manage-templates
- **Sanitize Prompts and Responses:** https://docs.cloud.google.com/model-armor/sanitize-prompts-responses
- **Configure Floor Settings:** https://docs.cloud.google.com/model-armor/configure-floor-settings
- **Locations & Feature Availability:** https://docs.cloud.google.com/model-armor/locations
- **Access Control with IAM (Roles & Permissions):** https://docs.cloud.google.com/model-armor/access-control/roles-permissions
- **Quotas and System Limits:** https://docs.cloud.google.com/model-armor/quotas
- **Model Armor Pricing:** https://cloud.google.com/security/products/model-armor
- **Best Practices & Integrations:** https://docs.cloud.google.com/model-armor/best-practices
- **`gcloud model-armor` CLI Reference:** https://docs.cloud.google.com/sdk/gcloud/reference/model-armor
