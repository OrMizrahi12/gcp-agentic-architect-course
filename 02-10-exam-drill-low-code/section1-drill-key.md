# Section 1 Exam Drill Study Card: Low-Code Decisions

**Course:** Google Cloud Certified Professional Agentic Architect (Exam Prep)  
**Module 2 · Lesson 2.10** · Exam Guide Section 1 (`1.1`, `1.2`, ~13% of Part 1)  
**Verified:** `2026-11-25` on official Google Cloud docs · **100% original scenarios**

Run the interactive terminal drill yourself:

```bash
python3 section1_drill.py
# Automated non-interactive preview:
python3 section1_drill.py --auto-preview --delay 0.8
```

---

## 1. Section 1 Decision Tree (Low-Code vs Custom Code)

| Deciding constraint in the scenario | Right tool | Key limits / facts to remember |
|---|---|---|
| Internal employees inside Gemini Enterprise web app; SaaS/Workspace/M365 connectors, triggers (manual/schedule/event), conditions, loops, HITL approvals | **Workflow Builder** (formerly Agent Designer) | Licensed seats per project & location; **sub-agent depth 1**, **sequential** sub-agents; Knowledge upload caps at **100 files / 20 MB each / 800,000 combined tokens**; Gemini 3.0+ models only |
| External customers (web widget, telephony, WhatsApp, CCaaS); multi-level agent tree; Python callbacks & guardrails; per-session pricing (`$0.50/session`) | **CX Agent Studio** | ADK-backed; multi-level sub-agents; `us`/`eu` multi-regions; no employee Gemini Enterprise seat needed |
| Strict sequential data collection/validation, deterministic state machine, built-in reprompts (`sys.no-input` / `sys.no-match`) | **Flow-based agent inside CX Agent Studio** (Dialogflow CX flow) | Owns **pages, transition routes, and event handlers**; runs as an encapsulated black box until `END_SESSION`; requires Customer Engagement Suite Service Agent → `Dialogflow API Client` role |
| Custom VPC/private hosting, parallel fan-out or graph workflows beyond depth 1, custom runtimes, raw audio/video multimodal pipelines | **Custom code (ADK)** on Agent Runtime / Cloud Run / GKE | Use when low-code limits or custom runtime/VPC constraints govern |

---

## 2. Five Named Section 1 Exam Traps

1. **Trap 1 — Pages, transition routes, and event handlers belong to CX Agent Studio flows, never Workflow Builder.**  
   Workflow Builder uses triggers, steps, variables, conditions, loops, and HITL steps. State-based flows (pages, intent/condition transition routes, event handlers) live in Dialogflow CX flows imported into **CX Agent Studio** as flow-based agents.
2. **Trap 2 — Uploaded static Knowledge vs a connected Agent Search data store.**  
   Files uploaded to Workflow Builder Knowledge load in full into the prompt context on every turn (20 MB/file, 100 files max, **800,000 combined tokens**, no live sync or document-level ACLs). Large, changing, or permission-restricted libraries require an access-controlled **Agent Search data store** (`aclEnabled: true` + `acl_info`).
3. **Trap 3 — `Search For Data` vs `Add Or Update Data` actions in Workflow Builder.**  
   `Search For Data` is toggled per individual action; `Add Or Update Data` is a connector-level all-or-nothing toggle. Mutative write actions **require** their supporting search/retrieval actions enabled (otherwise runs fail with `ENTITY_NOT_FOUND`), and connector writes (plus scheduled runs affecting others) pause for **human review**.
4. **Trap 4 — Gemini Enterprise licences are scoped per project and location.**  
   Stages: **Procure** (subscription on billing account) → **Distribute** (to projects and locations) → **Assign** (to users). Accessing apps in two locations (for example, `global` and `eu`) inside the **same** Google Cloud project requires **two separate licences**.
5. **Trap 5 — Federated vs ingestion connectors + Document AI Layout Parser annotations.**  
   **Federated connectors** send the live query string directly to the third-party backend (real-time results and source permission enforcement, zero indexed copy stored in Google Cloud, query text leaves to the third party). **Ingestion connectors** crawl and index copies inside Google Cloud. For scanned or layout-heavy PDFs with complex tables and embedded diagrams, configure the **Layout Parser** with **table annotation** and **image annotation** enabled (GA), rather than the digital parser (clean text only) or OCR parser (raw scanned text without layout/image annotations).

---

## 3. Five Original Drill Scenarios & Complete Elimination Key

### Q1 (Guide 1.1 · Trap 1) — Customer Verification & Builder Choice
**Scenario:** Kestrel Couriers launches an external phone and web support agent for retail shippers. Before issuing any claim, the agent must run strict 3-field identity validation with automatic reprompts on invalid input or silence, while answering open-ended shipment questions flexibly. You want minimal code and session-based pricing without buying employee licences.  
**Deciding constraint:** External phone/web + strict sequential validation & reprompts + minimal code + no employee licences.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Workflow Builder with pages, transition routes, and event handlers | Eliminated | **Trap 1:** Pages, transition routes, and event handlers belong to CX Agent Studio flows, never Workflow Builder; Workflow Builder is for licensed internal employees. |
| **B.** CX Agent Studio app + flow-based agent (pages, routes, event handlers) | **Verified Answer** | CX Agent Studio provides external web/telephony on per-session pricing with no employee seats and encapsulates deterministic Dialogflow CX flows until `END_SESSION`. |
| **C.** CX Agent Studio Global Instructions telling the LLM to never skip fields | Eliminated | System and Global Instructions guide LLM behavior probabilistically; they cannot guarantee strict state order or built-in `sys.no-input` / `sys.no-match` event handling. |
| **D.** Custom Python ADK service on GKE with a hand-coded telephony state machine | Eliminated | Violates the minimal-code constraint when CX Agent Studio natively provides telephony channels, ADK-backed steering, and deterministic flow-based agents. |

**Official docs (checked 2026-11-25):**
- `https://docs.cloud.google.com/gemini-enterprise-cx/cx-agent-studio/flow`
- `https://docs.cloud.google.com/dialogflow/cx/docs/concept/handler`

---

### Q2 (Guide 1.1 / 1.2 · Trap 2) — Large Contract Library & Regional ACLs
**Scenario:** An internal Workflow Builder chat agent serves 400 warehouse supervisors across 1,400 carrier contracts in Cloud Storage (~6 million tokens), updated weekly. Supervisors must only see contracts for their assigned region.  
**Deciding constraint:** 1,400 files (~6M tokens) + weekly updates + enforced per-region user ACLs.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Upload all 1,400 PDFs to Workflow Builder Knowledge; filter by prompt | Eliminated | **Trap 2:** Workflow Builder Knowledge caps at 100 files, 20 MB/file, and **800,000 combined tokens** loaded fully into context, with no enforced document ACLs. |
| **B.** Split files across 20 nested Workflow Builder sub-agents 3 levels deep | Eliminated | Workflow Builder enforces a hard **sub-agent depth of 1** (and runs sub-agents sequentially), and static uploads still lack automated sync and ACL enforcement. |
| **C.** Ingest into an ACL-enabled Agent Search data store (`acl_info`) for GE | **Verified Answer** | Connected Agent Search data stores index large document libraries for RAG past 800K tokens, support ongoing sync, and enforce per-document `acl_info` (`aclEnabled: true`). |
| **D.** Paste contract summaries into CX Agent Studio Global Instructions | Eliminated | Wrong product and scale: Global Instructions are concise rules sent on every turn in customer-facing CX Agent Studio, not an ACL-protected enterprise repository. |

**Official docs (checked 2026-11-25):**
- `https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/quotas-and-limits`
- `https://docs.cloud.google.com/gemini/enterprise/docs/identity`

---

### Q3 (Guide 1.1 · Trap 3) — Scheduled Jira Escalation Failures
**Scenario:** A scheduled Workflow Builder job updates overdue Jira freight claims every morning. You enabled `Add Or Update Data` but disabled `Search For Data` for least privilege; test runs fail with `ENTITY_NOT_FOUND`.  
**Deciding constraint:** Connector write fails `ENTITY_NOT_FOUND` + scheduled writes affecting others.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Enable supporting `Search For Data` actions + plan human review for writes | **Verified Answer** | Mutative actions require their supporting granular `Search For Data` actions enabled so the agent can resolve target records, and connector writes (plus scheduled actions affecting others) pause for human review. |
| **B.** Toggle only `update_issue` inside `Add Or Update Data` for unattended runs | Eliminated | **Trap 3:** `Add Or Update Data` is a connector-level all-or-nothing toggle (no per-action switch), skipping search triggers `ENTITY_NOT_FOUND`, and writes still pause for review. |
| **C.** Switch to a manual `@` chat trigger and turn off approval to skip lookup | Eliminated | Changing the trigger fixes neither missing target lookup (`ENTITY_NOT_FOUND`) nor connector write human-review governance. |
| **D.** Upload custom ADK Python code to the agent's Knowledge tab to call Jira | Eliminated | Workflow Builder's Knowledge tab only stores static reference files; existing ADK agents are attached as existing-agent steps, never uploaded as Knowledge. |

**Official docs (checked 2026-11-25):**
- `https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/workflows`
- `https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/quotas-and-limits`

---

### Q4 (Guide 1.2 · Trap 4) — Multi-Region EU App Access Denied
**Scenario:** Fifty analysts hold Gemini Enterprise Plus licences for an app in the `global` location of project `kestrel-ops`. After adding a second app in the `eu` multi-region of the same project `kestrel-ops`, those 50 analysts get access-denied errors.  
**Deciding constraint:** Same project + second location (`global` vs `eu`) + licensed users denied sign-in.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Switch `global` seats to Pay-as-you-go so one licence roams across regions | Eliminated | No Gemini Enterprise edition roams across locations; licences are always scoped per project and location. |
| **B.** Switch IdP from Google Identity to Workforce Identity Federation | Eliminated | Identity provider controls authentication and source compatibility (and switching IdPs wipes existing user chat history); it never replicates licences across locations. |
| **C.** Grant the 50 analysts `roles/discoveryengine.agentspaceAdmin` on `kestrel-ops` | Eliminated | IAM roles grant administrative permissions; signing in to any Gemini Enterprise app still requires an assigned user licence in that location. |
| **D.** Procure/distribute licences for `kestrel-ops` in `eu` and assign them to users | **Verified Answer** | **Trap 4:** Gemini Enterprise licences scope **per project and location** (`Procure → Distribute → Assign`); accessing apps in `global` and `eu` requires two separate licences. |

**Official docs (checked 2026-11-25):**
- `https://docs.cloud.google.com/gemini/enterprise/docs/licenses`
- `https://docs.cloud.google.com/gemini/enterprise/docs/configure-identity-provider`

---

### Q5 (Guide 1.2 · Trap 5) — Live Jira Permissions & Scanned Customs PDFs
**Scenario:** Ground a Gemini Enterprise app in two sources: (1) live Jira Cloud tickets with hourly ACL changes and zero indexed copies in GCP, and (2) scanned Cloud Storage customs PDFs with dense tariff tables and stamped freight diagrams.  
**Deciding constraint:** Zero GCP copy + live Jira ACLs AND scanned PDFs with dense tables + embedded diagrams.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Jira ingestion connector + default digital parser on customs PDFs | Eliminated | **Trap 5:** Ingestion crawls and stores indexed copies in Google Cloud (violating zero-copy and hourly live ACL freshness), and the digital parser fails on scanned PDFs, complex tables, and embedded diagrams. |
| **B.** Jira federated connector + Agent Search Layout Parser (table & image annotation) | **Verified Answer** | Federated connectors send live queries to Jira's backend (enforcing source permissions in real time without storing copies in GCP), and Agent Search Layout Parser with **table annotation** and **image annotation** extracts and describes both tables and diagrams. |
| **C.** Federated connectors for both Jira and Cloud Storage + OCR parser for PDFs | Eliminated | Cloud Storage is a first-party ingested data store (not a third-party federated backend), and the OCR parser only extracts raw scanned text without layout structure or image/table annotations. |
| **D.** Upload customs PDFs to WB Knowledge + block 3rd-party connectors via org policy | Eliminated | Blocking third-party connectors via `discoveryengine.managed.allowedDataSources` breaks Jira entirely, and Workflow Builder Knowledge hits upload caps without Layout Parser annotations. |

**Official docs (checked 2026-11-25):**
- `https://docs.cloud.google.com/gemini/enterprise/docs/connect-third-party-data-source`
- `https://docs.cloud.google.com/gemini/enterprise/docs/connect-jira-cloud`
- `https://docs.cloud.google.com/generative-ai-app-builder/docs/parse-chunk-documents`
