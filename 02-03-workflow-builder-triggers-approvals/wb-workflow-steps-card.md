# Exam Section 1.1 Card — Workflow Builder: Triggers, Steps & Approvals

Verified against live Google Cloud docs (`2026-11-26`).

## 1. Three Workflow Triggers

| Trigger | How it fires | Key exam constraints |
|---|---|---|
| Manual | `@workflow_name` in chat | Optional/required Input fields |
| Schedule | Min/hr/day/wk/mo, cron | Multi-region; 14d cred; <=5m lag |
| Event | Connector `App event` | Polling <=10m; filters; no retry |

- Automated Schedule and Event runs appear in **Agents -> Runs**, NOT in
  the **Chats** navigation menu.
- Conversational designer cannot add **HITL approvals**, **Event triggers**,
  or **Data filtering** — add those manually in the **Editor canvas**.

## 2. Six Step Categories & Limits

1. **Gemini Agent:** Instructions, Knowledge (20 MB/file, 100 files, 800k
   tokens) or live Drive/OneDrive, Connected apps, text or **JSON schema**.
2. **Flow control (`Condition`, `Filter`, `Loop`):** Deterministic branching
   (`AND`/`OR`), list filtering, and `For each` iteration over step outputs.
3. **Human in the loop (`Approval`, `Request info`):** Pauses runs in
   **`Needs Review`** inside the **Runs** tab before downstream writes run.
4. **MCP servers:** Dedicated deterministic **MCP step** vs dynamic
   **Gemini Agent** tool (`Tools & Integrations -> Authorize`, max 100).
5. **Existing agents (ADK & A2A only):** Dynamic latest version; context is
   isolated unless passed in prompt; pauses natively on A2A `input-required`
   or ADK `RequestInput` (same `taskId`). OAuth requires a fresh run.
6. **Hard canvas limits:** `100` nodes/flow · `20` skills/node · depth `1` ·
   **sequential** sub-agents (`1` at a time) · `1,500` accounts (`Groups`).

## 3. Connector Action Rule (`Search` vs `Add/Update`)

- **`Search For Data`:** Read-only; **per-action granular toggles** (`tune`)
  plus deterministic JQL/CQL/Drive/Gmail filters and in-line query testing.
- **`Add Or Update Data`:** Mutative writes; **connector-level all-or-
  nothing toggle**; **requires human review**.
- **Dependency trap:** Enabling `Add Or Update Data` without supporting
  `Search For Data` causes **`ENTITY_NOT_FOUND`** (cannot resolve IDs!).

## 4. Four-Way Low-Code & Orchestration Selector

| Surface | Primary job | Deciding constraint |
|---|---|---|
| **Workflow Builder** | Employee workflows | GE web app; HITL; 100 nodes |
| **CX Agent Studio** | Customer bots | Pages/routes; voice & chat |
| **App Integration** | System iPaaS | SaaS sync; map; 31d Suspend |
| **Cloud Workflows** | Serverless HTTP | YAML/JSON; regional; 1yr wait |
| **ADK Graph (code)** | Custom agents | Parallel fan-out; VPC; code |

## 5. Named Module 2 Exam Traps

- **Trap 1:** Turning on `Add Or Update Data` without `Search For Data`
  breaks writes with `ENTITY_NOT_FOUND`, and mutative writes need review.
- **Trap 2:** `"Pages and transition routes"` belong to **CX Agent Studio
  flows** (`L2.4`/`L2.5`), NEVER to Workflow Builder!
- **Trap 3:** Pick **Workflow Builder** for internal employee processes in
  Gemini Enterprise, **App Integration** for SaaS iPaaS transforms,
  **Cloud Workflows** for serverless GCP/HTTP APIs, and **ADK Graph** when
  you need parallel fan-out or custom VPC code.
