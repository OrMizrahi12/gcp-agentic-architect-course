# Lesson 2.1 — Gemini Enterprise: apps, data stores, agents and licences

This folder contains the standalone lab kit for **Lesson 2.1: Gemini Enterprise: apps, data stores, agents and licences** in the *Google Cloud Certified Professional Agentic Architect* course (**Exam Sections 1.1 & 1.2**).

Using the Kestrel Employee Hub scenario (`kestrel-employee-hub`, immutable `us` multi-region, `APP_TYPE_INTRANET`, RFC 2606 `@kestrel.example` principals), this kit lets you verify every edition rule, licence-scope trap, core building block, and zero-dollar cancellation step completely offline (`$0.00/hr`, Python 3.12+ standard library only):

1. **Compare all five Gemini Enterprise editions & trial limits:** Inspect **Business**, **Standard**, **Plus**, **Pay-as-you-go** (`$0` seat fee + `$5/GiB/month` storage + model usage), and **Frontline** side by side with verified 30-day Plus trial rules.
2. **Prove per-project & per-location licence binding (`Procure -> Distribute -> Assign`):** Run `check_user_access()` across five real exam scenarios (`maya` `prod/us` `ACCESS_GRANTED`, `liam` `prod/global -> prod/eu` `LICENSE_NOT_FOUND`, `liam` `prod/global -> dev/global` `LICENSE_NOT_FOUND`, `noah` Admin IAM without a seat `NO_LICENSE_ASSIGNED`, and `sara` Frontline creating an agent `FAILED_PRECONDITION`) plus exact `roles/discoveryengine.agentspace*` and billing IAM roles.
3. **Map all five building blocks & four Module 2 exam traps:** Inspect `ge_app_spec.json` (`Engine`, immutable `us` location, CMEK-before-create rule, Google Identity vs. global Workforce Identity Federation, Data Stores, Core Assistant + `$0` Model Armor inline PDF/image screening, `Search For Data` vs. `Add Or Update Data` + `ENTITY_NOT_FOUND`, all three Agent Types, and **Gemini Enterprise** vs. **CX Agent Studio** at `$0.50/session`).
4. **Cancel cleanly without surprise bills (`$0.00/hr`):** Follow the four-step Console cancellation checklist (`Plans & billing -> Edit -> uncheck Auto renewal`, `Manage users -> Unassign license`, max 1x/day reclaim, delete test apps/data stores) and run `./cleanup.sh --dry-run`.

All edition quotas, PAYG pricing rates, IAM role names, agent catalog updates (including the July 14, 2026 removal of Idea Generation), and cancellation steps were verified against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`ge_app_spec.json`](ge_app_spec.json) — Declarative Kestrel Employee Hub specification (`app_id: kestrel-employee-hub`, immutable `location: us`, `APP_TYPE_INTRANET`, Google Identity, GCS/BigQuery/Jira data stores, Model Armor `us`, Actions split, and all three verified Agent Types).
- [`ge_licence_plan.json`](ge_licence_plan.json) — Declarative five-edition comparison, verified pricing/trial guardrails, three-step `Procure -> Distribute -> Assign` allocations & test principals (`@kestrel.example`), and four-step cancellation checklist.
- [`ge_setup_lab.py`](ge_setup_lab.py) — Zero-dependency stdlib Python CLI (`--step overview | editions | licences | anatomy | cancel | all`) running deterministic per-project and per-location licence validation and anatomy summaries.
- [`test_ge_setup.py`](test_ge_setup.py) — 6 automated unit tests verifying JSON schemas, verified 2026-11-26 facts, all 5 `check_user_access()` licence/IAM/Frontline cases, CLI formatting bounds, `cleanup.sh` dry-run, and hygiene.
- [`ge-foundations-card.md`](ge-foundations-card.md) — One-page Exam Sections `1.1` & `1.2` quick-reference card covering the five editions, licence lifecycle + IAM roles, five building blocks, and four named Module 2 exam traps.
- [`cleanup.sh`](cleanup.sh) — Safe teardown & cancellation checklist helper (`--dry-run` default; optionally pass `--apply --project <PROJECT_ID>` if you created a live test Discovery Engine app).

## Quick start (100% offline, `$0.00/hr`)

```bash
# 1. Run all 6 automated unit tests (Python 3.12+, zero external packages)
python3 -m unittest -v test_ge_setup.py

# 2. Walk every lesson step in order
python3 ge_setup_lab.py --step overview
python3 ge_setup_lab.py --step editions
python3 ge_setup_lab.py --step licences
python3 ge_setup_lab.py --step anatomy
python3 ge_setup_lab.py --step cancel

# 3. Preview the clean cancellation & teardown checklist ($0.00/hr)
./cleanup.sh --dry-run
```

## Optional live Google Cloud teardown

If you provisioned a live test Gemini Enterprise Engine (for example `kestrel-employee-hub` in `us`) while following Module 2, preview the exact Discovery Engine `DELETE` command before applying:

```bash
./cleanup.sh --dry-run --project YOUR_PROJECT_ID --location us --app-id kestrel-employee-hub
./cleanup.sh --apply   --project YOUR_PROJECT_ID --location us --app-id kestrel-employee-hub
```

Remember to also disable **Auto renewal** under **Gemini Enterprise → Plans & billing** and unassign seats in **Manage users** if you activated a subscription or 30-day Plus trial.

## Official documentation (verified 2026-11-26)

- **Gemini Enterprise overview:** https://docs.cloud.google.com/gemini/enterprise/docs
- **Compare editions:** https://docs.cloud.google.com/gemini/enterprise/docs/editions
- **Quotas & pay-as-you-go usage:** https://docs.cloud.google.com/gemini/enterprise/docs/quotas-and-pay-as-you-go-usage
- **Subscriptions & licenses (`Procure -> Distribute -> Assign`):** https://docs.cloud.google.com/gemini/enterprise/docs/licenses
- **Licenses FAQ:** https://docs.cloud.google.com/gemini/enterprise/docs/licenses-faqs
- **IAM roles & permissions:** https://docs.cloud.google.com/gemini/enterprise/docs/access-control
- **Concepts & building blocks:** https://docs.cloud.google.com/gemini/enterprise/docs/concepts
- **Create an app & locations:** https://docs.cloud.google.com/gemini/enterprise/docs/create-app
- **Configure identity provider:** https://docs.cloud.google.com/gemini/enterprise/docs/configure-identity-provider
- **Agents overview:** https://docs.cloud.google.com/gemini/enterprise/docs/agents-overview
- **Assistant actions:** https://docs.cloud.google.com/gemini/enterprise/docs/assistant-use-actions
- **Model Armor integration:** https://docs.cloud.google.com/gemini/enterprise/docs/enable-model-armor
