# L2.2 Exam Facts Card: Workflow Builder Chat Agents & Sub-Agents

Exam Section 1.1 | Verified against official docs: 2026-11-26 | Cost: $0/hr

## 1. Workflow Builder Chat Agent Anatomy (Formerly Agent Designer)

- Surface : Gemini Enterprise web app (internal licensed employees ONLY).
- Admin   : Enable `Enable Agent Gallery` + `Enable chat agents` toggles.
- Modes   : Chat mode (NL prompt) + Designer mode (`Proceed to builder`).
  Note: Cloud sources (GCS, BigQuery, Cloud SQL) require Designer mode.
- Tabs    : `Flow` (main + sub-agents), `Schedule`, `Preview` (live test).
- Node    : Name, Description, Instructions, Model (Flash = low-latency
  lookups; Pro = multi-step synthesis), Data & tools, Knowledge,
  Personalization (unlimited starter prompts; UI shows up to 3 randomly).
- Launch  : Click `Create` to publish. Exiting early leaves `Draft` state
  (cannot be shared). Deleting the main node deletes all sub-agents.

## 2. Exact Verified Hard Limits (2026-11-26)

| Constraint                | Hard Limit         | Architectural Rule     |
|---------------------------|--------------------|------------------------|
| Sub-agent depth           | 1 level            | No nested sub-agents   |
| Sub-agents from chat root | 50 sub-agents      | Flat star routing only |
| Simultaneous sub-agents   | 1 at a time        | Sequential ONLY        |
| Nodes per flow            | 100 nodes          | Flow builder max       |
| Skills per node           | 20 skills          | Per-node tool cap      |
| Knowledge max file size   | 20 MB / file       | Direct upload cap      |
| Knowledge max files       | 100 / agent        | 10 files / batch       |
| Combined context tokens   | 800,000 tokens     | Files + chat + history |
| Sharing (IAM allow cap)   | 1,500 individuals  | Admin adds Group/WIF   |
| Daily creation quota      | 0 / 1 / 10 / Inf   | Front/Std/Plus/PAYG    |
| Execution schedules       | Multi-region only  | 14d creds, <=5m delay  |

Overflow error: `FILE_SIZE_TOO_LARGE` or `Input too long` (even if files
are < 20 MB each!). Scheduled external actions pause for HITL approval.

## 3. Uploaded Knowledge vs Enterprise Data Store (L2.7 / L2.8)

| Feature        | Uploaded Knowledge       | Enterprise Data Store      |
|----------------|--------------------------|----------------------------|
| Context load   | Full file on every turn  | Chunked & indexed (RAG)    |
| Scale          | <= 800K tok, <= 100 docs | 100 stores/app (up to 500) |
| Freshness      | Static snapshot only     | Synced / federated live    |
| Source ACLs    | NONE (all viewers read!) | Per-user ACLs preserved    |
| Best for       | Small SOPs, spreadsheets | >100-page / ACL corpora    |

## 4. Named Module 2 Traps & Builder Boundary

1. TRAP - Pages & transition routes: Belong to deterministic Dialogflow CX
   Flows in CX Agent Studio (L2.4/L2.5), NOT Workflow Builder!
2. TRAP - External customers: Public web/voice/messaging bots without an
   employee Gemini Enterprise seat belong in CX Agent Studio ($0.50/ses).
3. TRAP - Shared Knowledge ACL leak: Any user shared on the agent can read
   uploaded Knowledge files even without source permissions -> Data Store.
4. TRAP - Depth > 1 or parallel fan-out: Nested multi-level trees need CX
   Agent Studio or ADK; parallel sub-agent execution requires ADK.
