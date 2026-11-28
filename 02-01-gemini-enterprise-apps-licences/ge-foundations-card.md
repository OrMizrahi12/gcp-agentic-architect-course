# Gemini Enterprise Foundations — Exam Sections 1.1 & 1.2 Card
Verified 2026-11-26 against official Google Cloud Gemini Enterprise docs.

## 1. Editions, Pricing & 30-Day Trial (2026-11-26)

- **Business** (1-500 users, 25 GiB pooled/user): SaaS at
  `business.gemini.google`. No Cloud Console, no custom full-code agents,
  no Agent Marketplace, no AI developer tools.
- **Standard** (1+ users, 30 GiB/user): Cloud Console, full connectors,
  160 Assistant queries/day, 1 agent create/day pooled, 3 Deep Research/d,
  $10/user/mo AI dev tools weekly pool. Blended search rate-limited.
- **Plus** (1+ users, 75 GiB/user): 200 queries/day, 10 agent creates/day,
  10 Deep Research/day, $15/user/mo AI dev pool, full blended search.
- **Pay-as-you-go** (1 min seat): **$0 seat fee**, no quota caps; metered
  at **$5/GiB/mo** storage + Agent Platform / Claude token rates. Online
  self-serve accounts use prepaid credits; distributes ONLY to projects
  linked to the SAME Cloud Billing account.
- **Frontline** (requires 150+ Standard/Plus users, 2 GiB/user): Can only
  use admin-provisioned agents & install shared skills. 0/day creation
  quota, no Made-by-Google agents, no AI developer tools.
- **Seat Prices & Trial:** Exact Standard/Plus seat prices show live in
  Console (`Plans & billing`). Public 30-day Plus free trial exists w/o
  sales; trial seats cannot use PAYG above quota, and self-serve billing
  trials exclude AI developer tools.
- **Cancel Without Surprise Bills:** `Plans & billing` -> subscription ->
  `Edit` -> uncheck `Auto renewal` -> `Submit`. Unassign users in
  `Manage users` immediately; reclaim unassigned seats max 1x/day; delete
  test apps/data stores to avoid $5/GiB/mo storage charges.

## 2. Three-Step Licence Lifecycle & IAM Roles

1. **Procure** (Cloud Billing account): 1 active subscription per edition
   per billing account; non-transferable across billing accounts.
   Roles: `roles/billing.admin` (or `roles/consumerprocurement.orderAdmin`
   + `roles/billing.viewer`) + `roles/serviceusage.serviceUsageConsumer`.
2. **Distribute** (Project + Multi-Region `global`, `us`, or `eu`):
   **Exam rule:** Licences are bound per **project AND location**! A seat
   in `project-A / global` fails in `project-A / eu` & `project-B / global`.
   Moving seats: Unassign -> Reclaim (max 1x/day) -> Distribute -> Assign.
3. **Assign** (Users manually by email or automatically on first sign-in):
   IAM never replaces a licence! Users need BOTH an active seat in that
   `(project, location)` AND `roles/discoveryengine.agentspaceUser` (or
   `roles/discoveryengine.agentspaceRestrictedUser` + per-app User role).
   Admin role: `roles/discoveryengine.agentspaceAdmin`.

## 3. Five Core Building Blocks

1. **App (`Engine`, `APP_TYPE_INTRANET`):** Employee workspace locked to
   ONE immutable location (`global`/`us`/`eu`; CMEK must register before
   app creation) and ONE IdP (Google Identity recommended & required for
   Workspace; WIF at `--location=global` required for M365 ingestion;
   switching IdPs permanently wipes user chat history).
2. **Data Stores:** Structured, Unstructured, or Third-party (1 store per
   entity, console-created). Many-to-many with Apps (= blended search).
   Website data stores cannot attach to Gemini Enterprise apps.
3. **Assistant (`Core Assistant`):** Grounded Q&A with citations, no
   privilege escalation, uploaded PDF/image analysis, built-in Model Armor
   at $0 extra (screens PDFs/images, blocks PII, skips custom ADK/A2A),
   default-ON Metrics (42 days free) + optional OTel Traces (30 days).
4. **Actions:** Read-only `Search For Data` (granular per-action toggle)
   vs mutative `Add Or Update Data` (connector-level all-or-nothing,
   requires human review + supporting search actions or `ENTITY_NOT_FOUND`).
5. **Three Agent Types:**
   - **Made by Google:** Core Assistant, Deep Research, Data Insights (GA
     allowlist), Gemini Notebook for business, Co-Scientist (Preview).
     *(Idea Generation was removed July 14, 2026.)*
   - **Workflow Builder (GA, formerly Agent Designer):** Chat agents &
     workflows (`L2.2`-`L2.3`), governed by `Enable Workflow Builder`.
   - **Custom Organization:** Registered ADK (Agent Runtime), A2A (incl.
     Agent Registry imports with SPIFFE ID), Dialogflow, Marketplace.

## 4. Four Named Module 2 Exam Traps

1. **Per-Location Licence Binding:** Global seats do not unlock `us`/`eu`
   apps in the same project, and IAM admin roles do not replace seats.
2. **Uploaded Knowledge vs Data Store:** Workflow Builder Knowledge loads
   into context every turn (20 MB/file, 100 files, 800k combined tokens);
   large ACL-controlled corpora belong in an enterprise Data Store.
3. **Search vs Add/Update Actions:** Turning on `Add Or Update Data`
   without supporting `Search For Data` actions fails `ENTITY_NOT_FOUND`.
4. **Employee Hub vs Customer Bot:** Gemini Enterprise is for internal
   employees; external customers use **CX Agent Studio** (`$0.50/session`).
