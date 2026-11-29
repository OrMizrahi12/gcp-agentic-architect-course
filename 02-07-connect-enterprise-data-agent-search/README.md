# Lesson 2.7 — Connect enterprise data with Agent Search

This folder contains the standalone lab kit for **Lesson 2.7: Connect enterprise data with Agent Search** in the *Google Cloud Certified Professional Agentic Architect* course (**Exam Section 1.2**).

Using the **Kestrel Couriers** support search scenario (`kestrel-support-blended-us`, regional `us` multi-region on `us-discoveryengine.googleapis.com`), this kit lets you validate unstructured and structured Agent Search specifications, enforce immutable location matching, evaluate Ingestion versus Federated connectors, inspect multi-store grounded citations for parcel `KSL-2088`, and review all four Section `1.2` traps completely offline (`$0.00/hr`, Python 3.12+ standard library only):

1. **Validate unstructured (`CONTENT_REQUIRED`) and structured (`NO_CONTENT`) data stores & location enforcement:** Inspect `unstructured_store_spec.json` (`kestrel-sop-policies-us`, Layout Parser with Table and Image annotations, `500`-token chunks with `includeAncestorHeadings: true`, `<= 200 MB/file`, `<= 100,000` files/import) and `structured_store_spec.json` (`kestrel-sla-rates-us`, BigQuery `kestrel_ops.kestrel_sla_rates`, JSON Schema Draft `2020-12` with `searchable`, `indexable`, `retrievable`, `dynamicFacetable`, and `keyPropertyMapping`), then trigger `ERROR: LOCATION_MISMATCH` by attempting to attach `kestrel-eu-customs-eu` (`eu`) to Kestrel's `us` app.
2. **Evaluate Ingestion (Data Sync) vs Federated connectors across 4 real constraints:** Compare GCP-indexed hybrid ranking + scheduled ACL sync against zero-copy caller-OAuth live queries across residency, cross-source semantic ranking (`500k` PDFs + Confluence), rate-limited SaaS search backends, and second-by-second ServiceNow ticket freshness.
3. **Wire 3 matching `us` stores into one blended search app & ground answers inline:** Inspect `multi_store_app_spec.json` (`SEARCH_TIER_ENTERPRISE` + `SEARCH_ADD_ON_LLM`) mixing Ingestion (`kestrel-sop-policies-us`, `kestrel-sla-rates-us`) and Federated (`kestrel-jira-live-us`), then synthesize Kestrel's `0.96`-grounded response combining `[1]` GCS SOP policy PDF, `[2]` BigQuery `$50.00` `EXPRESS_STD` refund cap, and `[3]` live federated Jira ticket `KSL-2088` (`$125.00`).
4. **Master all 4 Exam Section `1.2` traps & tear down cleanly (`$0.00/hr`):** Review Federated query egress under third-party Terms of Service, Workflow Builder Uploaded Knowledge (`20 MB/file`, `100` files, `800,000` combined tokens, zero sync/ACLs) vs Enterprise Data Store, immutable locations & chunking lock, and single-store `engines.patch` / SharePoint federated PDF limits, then preview teardown with `bash cleanup.sh --dry-run`.

All API schemas, quotas, connector modes, grounding behaviors, and pricing figures were verified against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`unstructured_store_spec.json`](unstructured_store_spec.json) — Declarative Discovery Engine spec for `kestrel-sop-policies-us` (`us`, `CONTENT_REQUIRED`, Layout Parser with Table + Image annotation, `500`-token chunks preserving ancestor headings).
- [`structured_store_spec.json`](structured_store_spec.json) — Declarative Discovery Engine spec for `kestrel-sla-rates-us` (`us`, `NO_CONTENT`, BigQuery `kestrel_ops.kestrel_sla_rates`, JSON Schema Draft `2020-12` annotations and `keyPropertyMapping`).
- [`multi_store_app_spec.json`](multi_store_app_spec.json) — Declarative blended search app spec for `kestrel-support-blended-us` (`us-discoveryengine.googleapis.com`, `SEARCH_TIER_ENTERPRISE`, `SEARCH_ADD_ON_LLM`, 3 attached `us` stores + `kestrel-eu-customs-eu` mismatch candidate).
- [`kestrel_search_lab.py`](kestrel_search_lab.py) — Zero-dependency stdlib Python CLI (`--step stores | connectors | multi-store | ground | traps | all`) matching every terminal run in the lesson.
- [`test_agent_search_lab.py`](test_agent_search_lab.py) — 9 automated unit tests verifying unstructured/structured/blended specs, cross-region `LOCATION_MISMATCH` rejection, all 4 connector verdicts, multi-store `[1]`/`[2]`/`[3]` citations, CLI width/row bounds, `cleanup.sh` dry-run, and hygiene.
- [`agent-search-connectors-card.md`](agent-search-connectors-card.md) — Printable one-page Exam Section `1.2` quick-reference card covering data store types, Ingestion vs Federated connectors, Uploaded Knowledge vs Enterprise Data Store, and blended search rules.
- [`cleanup.sh`](cleanup.sh) — Safe teardown script (`--dry-run` default, `--execute` for live resources) that deletes the blended engine first and then all three data stores (`$0.00/hr` idle).

## Quick start (100% offline, `$0.00/hr`)

```bash
# 1. Run all 9 automated unit tests (Python 3.12+, zero external packages)
python3 -m unittest discover -v

# 2. Walk every lesson step in order
python3 kestrel_search_lab.py --step stores
python3 kestrel_search_lab.py --step connectors
python3 kestrel_search_lab.py --step multi-store
python3 kestrel_search_lab.py --step ground
python3 kestrel_search_lab.py --step traps

# 3. Preview clean teardown order ($0.00/hr idle)
bash cleanup.sh --dry-run
```

## Optional live Google Cloud teardown

If you created the test Agent Search engine and data stores in your own Google Cloud project while following the lesson, preview and then execute teardown (engine deleted first so attached stores unlock):

```bash
export GOOGLE_CLOUD_PROJECT="YOUR_PROJECT_ID"
export AGENT_SEARCH_LOCATION="us"

bash cleanup.sh --dry-run
bash cleanup.sh --execute
```

Agent Search includes **10,000 free queries/month** and **10 GiB free index storage**; deleting test engines and stores ensures `$0.00/hr` idle storage charges.

## Official documentation (verified 2026-11-26)

- **Gemini Enterprise — About apps and data stores:** https://docs.cloud.google.com/gemini/enterprise/docs/apps-data-stores
- **Agent Search — Create a data store:** https://docs.cloud.google.com/generative-ai-app-builder/docs/create-data-store-es
- **Agent Search — Prepare data for ingesting:** https://docs.cloud.google.com/generative-ai-app-builder/docs/prepare-data
- **Agent Search — Parse and chunk documents:** https://docs.cloud.google.com/generative-ai-app-builder/docs/parse-chunk-documents
- **Agent Search — Provide or auto-detect a schema:** https://docs.cloud.google.com/generative-ai-app-builder/docs/provide-schema
- **Agent Search — Create a search app (engine):** https://docs.cloud.google.com/generative-ai-app-builder/docs/create-engine-es
- **Agent Search — Locations (`global`, `us`, `eu`):** https://docs.cloud.google.com/generative-ai-app-builder/docs/locations
- **Agent Search — Get answers & grounding:** https://docs.cloud.google.com/generative-ai-app-builder/docs/answer
- **Gemini Enterprise — Connect a third-party data source:** https://docs.cloud.google.com/gemini/enterprise/docs/connect-third-party-data-source
- **Gemini Enterprise — Connect Jira Cloud / ServiceNow / SharePoint:** https://docs.cloud.google.com/gemini/enterprise/docs/connect-jira-cloud
- **Workflow Builder — Quotas and limits (`800,000` Knowledge tokens):** https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/quotas-and-limits
- **Agent Search — Pricing:** https://cloud.google.com/generative-ai-app-builder/pricing
