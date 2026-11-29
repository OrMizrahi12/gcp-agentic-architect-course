# Lesson 9.11 — Identity propagation and secure access to data

This folder contains the standalone Kestrel Couriers identity-propagation and secure-data-access workbench (100% Python standard library, `$0.00/hr` idle local execution), the BigQuery Row-Level Security GoogleSQL policy, the RFC 8707 audience-pinned tool scope registry, the Exam Section `5.2` quick-reference card, the local cleanup script, and the 7-test automated verification suite for **Lesson 9.11: Identity propagation and secure access to data** in the *Google Cloud Certified Professional Agentic Architect* course.

Every Agent Identity Auth Manager 3LO delegation pattern, RFC 8693 Token Exchange (`sub` + `act` SPIFFE ID) & RFC 8707 Resource Indicators / MCP Token Passthrough ban rule, BigQuery Row-Level Security (`SESSION_USER()`, two-policy pattern, auto-granted `bigquery.filteredDataViewer`) and Column-Level Access Control (`roles/datacatalog.categoryFineGrainedReader`), Agent Search document ACL (`acl_info.readers`, `aclEnabled=true` at data-store creation, Workforce Identity Federation), MCP Toolbox (`authServices` authenticated parameters + `scopesRequired`), BigQuery MCP (`execute_sql_readonly` vs. `execute_sql`), Dual-Attribution Cloud Audit Log `protoPayload` schema (`principalEmail`, `serviceDelegationHistory.originalPrincipal`, `principal://agents.global...`, `callerAgent`, `is_agentic=true`, opt-in `DATA_READ` on `mcp.googleapis.com`, `roles/logging.privateLogViewer`), and Permission Intersection formula (`User ACL ∩ Tool Registered Scope ∩ Agent Policy/PAB`) was verified live against official Google Cloud, MCP, and IETF documentation on **November 26, 2026**.

## Files in this kit

- [`bigquery_rls_policy.sql`](bigquery_rls_policy.sql) — Official two-policy GoogleSQL BigQuery Row-Level Security DDL (`kestrel_shipments_maint_full` + `kestrel_shipments_owner_rls` with `FILTER USING (owner_email = SESSION_USER())`) plus the optional dynamic region lookup-table pattern and Column-Level Access Control policy-tag note.
- [`tool_scope_registry.json`](tool_scope_registry.json) — RFC 8707 audience-pinned 3LO tool registrations for `lookup_parcel` (`kestrel-parcels-api`, `["kestrel.parcels.read"]`, `GET`) and `query_shipping_bq` (`bigquery.googleapis.com`, `["bigquery.readonly"]`, `SELECT`, `SESSION_USER()`), plus `pab_eligible_projects: ["kestrel-paa-lab"]`.
- [`identity_propagation_lab.py`](identity_propagation_lab.py) — Pure Python 3 standard-library CLI (`--step propagate | rls | audit | scope | all`) demonstrating RFC 8693/8707 delegated token exchange (`200 OK`) vs. banned raw Token Passthrough (`401 INVALID_AUDIENCE`), BigQuery RLS/CLS isolating Alice (`2` EU-West rows, `0` US-Gov leaks, `[MASKED:CLS_TAG]`) vs. Bob (`2` US-Gov rows) vs. a shared 2LO service account (`4` rows leaked), Dual-Attribution Cloud Audit Log validation (`PASS: DUAL ATTRIBUTION` vs. `FAIL: AUDIT_BLIND_SPOT`), and Permission Intersection blocking `admin@example.com` `DELETE` (`403 INSUFFICIENT_SCOPE`) and unlisted projects (`403 PAB_DENIED`).
- [`identity-propagation-card.md`](identity-propagation-card.md) — One-page Exam Section `5.2` quick-reference field card comparing `Shared 2LO SA` vs. `Raw Passthrough` vs. `Delegated 3LO`, summarizing the Permission Intersection formula across BigQuery RLS/CLS, Agent Search, MCP Toolbox, and BigQuery MCP, listing the Dual-Attribution Audit Log checklist, and dismantling four named Exam Section `5.2` traps.
- [`cleanup.sh`](cleanup.sh) — `--dry-run` (default) / `--apply` teardown script removing local `__pycache__` and `.pytest_cache` directories, printing optional BigQuery / Agent Identity cleanup commands, and confirming `$0.00/hr` idle cloud cost.
- [`test_identity_propagation.py`](test_identity_propagation.py) — 7 automated unit tests verifying delegated token exchange vs. Token Passthrough (`401`) and cross-tenant owner denial (`403`), BigQuery RLS/CLS isolation and default-deny (`0` rows) vs. shared 2LO SA leakage, dual-attribution Cloud Audit Log validation vs. audit blind spots, admin `DELETE`/`UPDATE` scope capping (`403 INSUFFICIENT_SCOPE`) and PAB enforcement (`403 PAB_DENIED`), GoogleSQL/registry structure, CLI output widths (`<= 76` columns) + `cleanup.sh`, and zero privacy/secret leaks.

## Quick start (local, `$0.00`)

No cloud project, credentials, or third-party dependencies are required (Python 3.10+ standard library):

```bash
# 1. Step 1: Delegated 3LO/RFC 8693/8707 token exchange (200 OK) vs. raw Token Passthrough (401)
python3 identity_propagation_lab.py --step propagate

# 2. Inspect the BigQuery Row-Level Security GoogleSQL two-policy DDL
sed -n '12,24p' bigquery_rls_policy.sql

# 3. Step 2: BigQuery RLS/CLS isolation (Alice vs. Bob vs. shared 2LO service account leak)
python3 identity_propagation_lab.py --step rls

# 4. Step 3: Dual-attribution Cloud Audit Log protoPayload validation & opt-in/viewer rules
python3 identity_propagation_lab.py --step audit

# 5. Step 4: Permission intersection (User ACL ∩ Tool Registered Scope ∩ Agent PAB)
python3 identity_propagation_lab.py --step scope

# 6. Review the Exam Section 5.2 quick-reference field card (traps 1-4 at lines 26-48)
cat identity-propagation-card.md

# 7. Run all 7 automated unit tests (stdlib unittest or pytest via uv)
python3 -B -m unittest discover -v
uv run --with pytest pytest -q

# 8. Preview local cleanup ($0.00/hr idle) & run the full verified end-to-end summary
bash cleanup.sh --dry-run
python3 identity_propagation_lab.py --step all
```

## Cost & cleanup

- **Local execution cost:** `$0.00` (100% local Python standard library; zero cloud APIs or external services called).
- **Idle cloud cost:** `$0.00/hr` (no Google Cloud resources provisioned).
- Run `bash cleanup.sh --apply` to remove local `__pycache__` and `.pytest_cache` directories.

## Official documentation (verified 2026-11-26)

- **IAM — Agent Identity Overview:** https://docs.cloud.google.com/iam/docs/agent-identity-overview
- **IAM — Authenticate Using 3-Legged OAuth with Auth Manager:** https://docs.cloud.google.com/iam/docs/auth-with-3lo-v2
- **IAM — Auth Manager Overview:** https://docs.cloud.google.com/iam/docs/auth-manager-overview
- **IAM — Principal Access Boundary (PAB) Policies:** https://docs.cloud.google.com/iam/docs/principal-access-boundary-policies
- **Gemini Enterprise Agent Platform — Identity Delegation Architecture:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/identity-delegation-architecture
- **Gemini Enterprise Agent Platform — Observability & Dual Attribution:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/observability/overview
- **Cloud Logging — AuditLog (`protoPayload`) REST Schema:** https://docs.cloud.google.com/logging/docs/reference/audit/auditlog/rest/Shared.Types/AuditLog
- **Cloud Logging — Cloud Audit Logs Overview (`roles/logging.privateLogViewer`):** https://docs.cloud.google.com/logging/docs/audit
- **Google Cloud MCP — Audit Logging (`mcp.googleapis.com` opt-in):** https://docs.cloud.google.com/mcp/audit-logging
- **BigQuery — Manage Row-Level Security (`SESSION_USER()`):** https://docs.cloud.google.com/bigquery/docs/managing-row-level-security
- **BigQuery — Column-Level Access Control (`roles/datacatalog.categoryFineGrainedReader`):** https://docs.cloud.google.com/bigquery/docs/column-level-security-intro
- **BigQuery — Remote BigQuery MCP (`execute_sql_readonly`):** https://docs.cloud.google.com/bigquery/docs/use-bigquery-mcp
- **Agent Search — Data Source Access Control (`acl_info.readers`):** https://docs.cloud.google.com/generative-ai-app-builder/docs/data-source-access-control
- **MCP Toolbox — Authenticated Parameters & `scopesRequired`:** https://mcp-toolbox.dev/documentation/configuration/tools/
- **MCP Specification — Security Best Practices (Token Passthrough Ban):** https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices
- **IETF RFC 8693 (OAuth 2.0 Token Exchange) & RFC 8707 (Resource Indicators):** https://www.rfc-editor.org/rfc/rfc8693.txt and https://www.rfc-editor.org/rfc/rfc8707.txt
