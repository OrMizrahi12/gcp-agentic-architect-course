# Lesson 9.12 — Exam Drill: Security and Governance

Module 9 capstone drill covering **Exam Guide Sections 5.1 & 5.2** (*Securing and governing agentic workflows*, ~15% exam weight): look-alike network product disqualification (Cloud Armor, standalone Secure Web Proxy, Cloud Service Mesh, API Gateway, catalog-only Agent Registry, standalone VPC-SC, and Model Armor Basic SDP); Agent-to-Anywhere Gateway + `$0.00` Agent Registry default-deny + `<1 ms` UAP V2 CEL (`DRY_RUN` -> omit key to enforce, exact platform hostnames avoiding `498`, W3C `traceparent`, non-streaming Semantic Governance); Agent Identity per-agent zero-key SPIFFE IDs and Organization-level PAB (`enforcementVersion: "4"`, project agent `principalSet`, never grants) vs IAM Deny/Allow and VPC-SC; Model Armor global Org Floor Settings (`roles/modelarmor.floorSettingsAdmin`, project-only `integratedServices`, floor conformance skips SDP), MCP sanitization boundary (`tools/call`/`prompts/get` vs skipped `tools/list`/`resources/*`), Gemini Enterprise gaps, ADK `2.15.1` `App(plugins=[ModelArmorPlugin])`, Basic vs Advanced SDP (same region + intersection rule + Cloud KMS `cryptoDeterministicConfig`) vs Standalone SDP (`dlp.googleapis.com`) for BigQuery/GCS at rest; and 3LO OAuth PKCE `S256` + RFC 8693/8707 Token Passthrough ban (`401`), Permission Intersection (`User ACL ∩ Tool Scope ∩ Agent PAB`), BigQuery RLS `SESSION_USER()`, opt-in `DATA_READ` audit logs (`roles/logging.privateLogViewer`), and selective ADK HITL confirmation (`FunctionTool(require_confirmation=predicate)` + `ResumabilityConfig`, `RequestInput` vs absent `HumanInputNode`, A2A `TASK_STATE_INPUT_REQUIRED`, and low-code approval surfaces). All APIs, roles, and limits are verified against official ADK `2.15.1` and Google Cloud documentation (`2026-11-26`).

## Files in This Kit

- **`section5_drill.py`** — Self-contained Python 3 standard-library interactive terminal drill (zero cloud account or third-party packages required). Walks through the Section 5 Look-Alike Disqualifier Map, Control-Layer Matrix, **5 original Section 5.1 & 5.2 exam scenarios** (`Q1=C · Q2=A · Q3=D · Q4=B · Q5=C`) across 6 structured elimination stages (`READ` -> `CONSTRAINT` -> `ELIM 1..3/3` -> `VERIFIED`), the `5 / 5 VERIFIED` scorecard, and the Six Named Module 9 Traps recap.
- **`test_section5_drill.py`** — Standard-library `unittest` suite (`8/8` checks) verifying layout width/height (`<= 76x24`), balanced answer distribution, terminal cursor hide/restore safety, selector width, and CLI flags.
- **`section5-lookalike-selector.md`** — Printable and terminal-friendly (`<= 76` columns) Section 5 Look-Alike Disqualifier Matrix, Control-Layer Selector Card, all six named Module 9 traps, and the full 5-question / 20-option elimination key.

## Running the Drill and Tests Locally

```bash
# Run the interactive terminal drill
# Keys: Enter/Space: next | b: back | l: lookalikes | m: matrix | 1-5: Q | s: score | t: traps | q: quit
python3 section5_drill.py

# Jump straight to one screen or run the layout self-check
python3 section5_drill.py --screen lookalikes
python3 section5_drill.py --check-layout

# Run the unit test suite (8/8 checks)
python3 -B -m unittest -v test_section5_drill.py

# Print the terminal-sized quick-reference tables
sed -n '9,25p' section5-lookalike-selector.md    # Look-Alike Disqualifier Matrix
sed -n '31,47p' section5-lookalike-selector.md   # Section 5 Control-Layer Selector
```

## Three Section 5 Security & Governance Pillars

1. **Look-Alike Elimination (Agent Gateway + Registry vs Network Proxies):** Disqualify Cloud Armor (inbound DDoS/WAF), standalone Secure Web Proxy (URL proxy lacking Registry/MCP/Model Armor), Cloud Service Mesh (Envoy microservice mTLS mesh), and API Gateway (OpenAPI 2.0 REST ingress) for agent egress governance. Pair Agent Registry (`$0.00 Always` catalog-only) with an Agent-to-Anywhere Gateway for default-deny egress, `<1 ms` UAP V2 CEL (`mcp_server.tool.name`, `read_only_hint`), safe `iamEnforcementMode: "DRY_RUN"` rollout (omit the key in CLI/Terraform to enforce), exact platform hostnames (no `*.googleapis.com` wildcard -> `498`), W3C `traceparent` forwarding, and remember Semantic Governance supports non-streaming model paths only.
2. **Control-Layer Matching (SPIFFE + Org PAB + Model Armor + SDP):** Mint per-agent non-impersonable zero-key SPIFFE identities with Agent Identity and bind Org-level PAB (`enforcementVersion: "4"`, never grants, rejects single SPIFFE IDs) to the project agent `principalSet` alongside IAM Deny/Allow and VPC-SC (network/data perimeter). Enforce Org safety floors with `roles/modelarmor.floorSettingsAdmin` (`integratedServices` is project-only; floor conformance skips SDP), close the MCP `tools/list` and `resources/*` sanitization gap through Agent Registry/Gateway, wire ADK `App(plugins=[ModelArmorPlugin])` for `after_tool_callback`, and separate same-region Advanced SDP + Cloud KMS `cryptoDeterministicConfig` inline from Standalone SDP (`dlp.googleapis.com`) profiling and scrubbing BigQuery/GCS at rest.
3. **Permission Intersection & Selective HITL (3LO + RLS + Audit + Resumability):** Propagate human identity with 3LO PKCE `S256` + RFC 8693/8707 Token Exchange (never raw Token Passthrough -> `401`) so effective access stays `User ACL ∩ Tool Scope ∩ Agent PAB` and BigQuery RLS `SESSION_USER()` isolates tenants. Enable opt-in `DATA_READ` audit logs outside BigQuery (`mcp.googleapis.com`) and read dual human+agent (`is_agentic=true`) Data Access logs with `roles/logging.privateLogViewer` (`logging.viewer` cannot read them). Gate only high-impact writes or thresholds (`FunctionTool(require_confirmation=predicate)` + `ResumabilityConfig`, noting `DatabaseSessionService`/`VertexAiSessionService` are unsupported for confirmation, ADK graphs yield `RequestInput` rather than non-existent `HumanInputNode`, and A2A pauses map to `TASK_STATE_INPUT_REQUIRED`).
