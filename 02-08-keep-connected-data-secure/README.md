# Lesson 2.8 — Keep connected data secure

This folder contains the standalone lab kit for **Lesson 2.8: Keep connected data secure** in the *Google Cloud Certified Professional Agentic Architect* course (**Exam Section 1.2**).

Using the **Kestrel Couriers** connected-data security workbench (`kestrel_connected_security`, 4 RFC 2606 `@kestrel.example` ACL documents for Alice in `eu-dispatch@kestrel.example` and Bob in `finance-exec@kestrel.example`), this kit lets you verify every Identity Provider (IdP) rule, creation-locked Access Control List (ACL) guardrail, Organization Policy connector allowlist, VPC Service Controls / CMEK requirement, and Section `1.2` exam trap completely offline (`$0.00/hr`, Python 3.12+ standard library only):

1. **Gate 1 — Identity Provider & Identity Mapping (`--step idp`):** Contrast **Google Identity** (required for Google Workspace connectors like Drive/Gmail and default for Cloud Storage/BigQuery) against **Workforce Identity Federation** (mandatory for Microsoft 365 SharePoint/OneDrive/Outlook ingestion with Microsoft Entra ID, or unsynced Okta/Entra ID). Verify that Workforce Identity Pools must be created at the organization level in `--location=global` even for `us` or `eu` apps, map `google.subject=assertion.email.lowerAscii()` (never an Entra GUID), note Entra group claim limits (150 SAML / 200 OIDC), bridge custom third-party SaaS roles (`externalEntityId: "jira-eu-dispatch"`) via a creation-locked **Identity Mapping Store**, and respect the immutability rule that switching IdP types or workforce pools wipes chat history and requires deleting and recreating ingested data stores.
2. **Gate 3 — Custom Data Source ACLs & Creation-Time Lock (`--step acl`):** Inspect [`acl_datastore_create.json`](acl_datastore_create.json) (`industryVertical: "GENERIC"`, `contentConfig: "CONTENT_REQUIRED"`, `aclEnabled: true`) and verify that toggling `aclEnabled` after creation is permanently rejected (`FAILED_PRECONDITION: ACL_MUST_BE_SET_AT_CREATION` locally; Discovery Engine API rejects `acl_enabled` as an immutable path and disables `ListDocuments` and the Console `Data > Documents` viewer on ACL-enabled stores). Query Kestrel's four NDJSON documents in [`kestrel_docs_with_acl.jsonl`](kestrel_docs_with_acl.jsonl) (`<= 3,000` readers/doc) to confirm Alice (`eu-dispatch`) retrieves strictly 2 documents (`ksl-sop-001` via `idpWide: true` and `ksl-eu-042` via `groupId`/`externalEntityId`) with 0 Finance leaks, Bob (`finance-exec`) retrieves strictly 2 documents (`ksl-sop-001` and `ksl-fin-099`) with 0 EU-Dispatch leaks, and `ksl-unlab-004` (`aclInfo: {}`) is **default-denied** for everyone.
3. **Gate 2 — Organization Policy Connector Allowlist + VPC-SC & CMEK (`--step org-policy`):** Inspect [`org_policy_allowed_connectors.yaml`](org_policy_allowed_connectors.yaml) for the managed Organization Policy constraint `discoveryengine.managed.allowedDataSources` (`enforce: true`, `allowedDataSources: [gcs, bigquery, jira]`, `enforcedProjects: [projects/kestrel/]`), verifying `gcs`, `bigquery`, and `jira` return `ALLOW` while `slack`, `box`, and `dropbox` fail with `DENY (BLOCKED BY ORG POLICY)`. Pair it with companion constraints (`discoveryengine.managed.allowedEgressFqdns`, `discoveryengine.managed.disableCustomMcpServerConnector`), **VPC Service Controls** (`discoveryengine.googleapis.com`, which auto-enforces connector policies and blocks new connectors until allowlisted), and **CMEK** (US/EU multi-region + 3 single-region keys for third-party connectors, registered before creating apps/stores because keys cannot be modified or removed once set).
4. **Four named Exam Section 1.2 traps (`--step traps`):** Review post-creation `aclEnabled` immutability, empty `aclInfo` default-deny on public SOPs, Cloud Storage bucket IAM viewer roles vs Agent Search index ACLs, and user training vs managed Organization Policy enforcement.

All Identity Provider rules, Discovery Engine REST schemas, ACL limits, Organization Policy constraints, VPC-SC perimeters, and CMEK requirements were verified against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`acl_datastore_create.json`](acl_datastore_create.json) — Valid Discovery Engine `v1` DataStore creation payload locking `"aclEnabled": true` (`industryVertical: "GENERIC"`, `contentConfig: "CONTENT_REQUIRED"`).
- [`kestrel_docs_with_acl.jsonl`](kestrel_docs_with_acl.jsonl) — Four NDJSON Kestrel documents covering `idpWide: true` (public SOP), `groupId` + `externalEntityId` (EU-Dispatch), `groupId` (Finance), and empty `aclInfo: {}` (default-deny).
- [`org_policy_allowed_connectors.yaml`](org_policy_allowed_connectors.yaml) — Managed Organization Policy YAML for `discoveryengine.managed.allowedDataSources` (`allowedDataSources` + `enforcedProjects`).
- [`connected_security_lab.py`](connected_security_lab.py) — Zero-dependency stdlib Python CLI (`--step idp | acl | org-policy | traps | all`) verifying all three connected-data security gates and printing <= 76-column summaries.
- [`test_connected_security.py`](test_connected_security.py) — 7 automated unit tests verifying DataStore schema, creation-time ACL immutability, reader caps, Alice/Bob/Cara zero-leak isolation & default-deny, IdP selection, Org Policy YAML & VPC-SC enforcement, output bounds, and cleanup dry-run.
- [`connected-data-security-card.md`](connected-data-security-card.md) — One-page Exam Section `1.2` quick-reference card covering Gates 1–3 and all four named security traps.
- [`cleanup.sh`](cleanup.sh) — Safe local cache teardown helper (`--dry-run` default; `--apply` clears local `__pycache__` and `.pytest_cache`) plus optional `gcloud org-policies reset` guidance confirming `$0.00/hr` idle cost.

## Quick start (100% offline, `$0.00/hr`)

```bash
# 1. Run all 7 automated unit tests (Python 3.12+, zero external packages)
python3 -B -m unittest -v test_connected_security.py
# Or with pytest + PyYAML schema validation:
uv run --with pyyaml --with pytest pytest -v test_connected_security.py

# 2. Walk every lesson step in order
python3 connected_security_lab.py --step idp
cat acl_datastore_create.json
python3 connected_security_lab.py --step acl
cat org_policy_allowed_connectors.yaml
python3 connected_security_lab.py --step org-policy
python3 connected_security_lab.py --step traps
python3 connected_security_lab.py --step all

# 3. Preview clean teardown ($0.00/hr idle)
bash cleanup.sh --dry-run
```

## Optional live Google Cloud teardown

If you created test ACL data stores or applied a test Organization Policy in your own Google Cloud project while following this lesson:

```bash
# Reset project-level connector Organization Policy (if applied)
gcloud org-policies reset discoveryengine.managed.allowedDataSources \
  --project="${GOOGLE_CLOUD_PROJECT}"
```

Delete any temporary test data stores or Gemini Enterprise apps in **AI Applications / Gemini Enterprise → Data stores** and **Apps**, and unassign/cancel any temporary trial licenses to guarantee **`$0.00/hr`** idle cost.

## Official documentation (verified 2026-11-26)

- **Configure identity provider (Gemini Enterprise):** https://docs.cloud.google.com/gemini/enterprise/docs/configure-identity-provider
- **Data source access control (Gemini Enterprise):** https://docs.cloud.google.com/gemini/enterprise/docs/identity
- **Set up data source access control (Agent Search):** https://docs.cloud.google.com/generative-ai-app-builder/docs/data-source-access-control
- **Identity Mapping Store (third-party SaaS roles):** https://docs.cloud.google.com/gemini/enterprise/docs/identity-mapping
- **Discovery Engine REST `DataStore` (`aclEnabled`, `identityMappingStore`):** https://docs.cloud.google.com/generative-ai-app-builder/docs/reference/rest/v1/projects.locations.collections.dataStores
- **Discovery Engine REST `Document` (`aclInfo`):** https://docs.cloud.google.com/generative-ai-app-builder/docs/reference/rest/v1/projects.locations.collections.dataStores.branches.documents
- **Configure allowed data sources (`discoveryengine.managed.allowedDataSources`):** https://docs.cloud.google.com/gemini/enterprise/docs/connectors/configure-allowed-data-sources
- **Managed policy constraints overview (VPC-SC & `enforcedProjects`):** https://docs.cloud.google.com/gemini/enterprise/docs/connectors/managed-policy-constraints-overview
- **Configure allowed egress FQDNs:** https://docs.cloud.google.com/gemini/enterprise/docs/connectors/configure-allowed-egress-fqdns
- **Custom organization policy constraints (CEL):** https://docs.cloud.google.com/gemini/enterprise/docs/org-policy-custom-constraints
- **Secure your app with VPC Service Controls:** https://docs.cloud.google.com/gemini/enterprise/docs/use-vpc-service-controls
- **Customer-managed encryption keys (CMEK):** https://docs.cloud.google.com/gemini/enterprise/docs/cmek
