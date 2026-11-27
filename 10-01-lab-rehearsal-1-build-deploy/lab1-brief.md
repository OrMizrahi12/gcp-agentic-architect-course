# Lab Rehearsal 1: Build & Deploy Against the Clock (Part 2)

- **Scenario:** Kestrel Couriers Delay-Triage Pipeline (`kestrel_triage`)
- **Time Limit:** **45 minutes** (strict exam-style timed rehearsal)
- **Target Stack:** `google-adk[eval]==2.15.1` · `google-agents-cli==1.16.0`
- **Runtime:** Vertex AI Agent Runtime (`us-central1`, `$0.00/hr` idle)

---

## Scenario Brief

Kestrel Couriers needs a production-ready delay-triage multi-agent workflow
built, locally evaluated, and deployed to Agent Runtime before a 45-minute
clock expires. You start from `starter/kestrel_triage/`. Your finished
package must pass all six graded requirements (`100/100`) verified by
`python3 grade_lab1.py --target <starter|solution>`.

---

## 45-Minute Time-Boxing Plan

| Window    | Phase                       | Exit Gate                     |
|-----------|-----------------------------|-------------------------------|
| 00-05 min | Brief & Env Preflight       | 6-req checklist + CLI check   |
| 05-20 min | Build Pipeline, HITL, Limit | R1-R3 wired, zero deprecated  |
| 20-30 min | Evalset & Local Tests       | R4 evalset + pytest passing   |
| 30-40 min | Deploy + Smoke Query        | R5 deployed, R6 smoke passed  |
| 40-45 min | Requirement Audit & Hygiene | 6/6 PASS, zero loose ends     |

---

## Graded Requirements (100 Points Total)

### R1 (20 pts) — 3-Stage `SequentialAgent`, Tiered Models & `output_key`
- Build `kestrel_triage_pipeline` as a `SequentialAgent` exported as
  `root_agent` in `kestrel_triage/agent.py` (re-exported in `__init__.py`).
- Stage 1: `intake_classifier` (`LlmAgent`, `gemini-3.5-flash-lite`,
  `output_key="triage_ticket"`) parses parcel ID, delay hours, and USD ask.
- Stage 2: `policy_resolver` (`LlmAgent`, `gemini-3.8-flash`, reads
  `{triage_ticket}`, `output_key="credit_decision"`) calls R2 tools.
- Stage 3: `customer_responder` (`LlmAgent`, `gemini-3.5-flash-lite`, reads
  `{triage_ticket}` and `{credit_decision}`, `output_key="final_reply"`).

### R2 (20 pts) — Typed Tools with Conditional HITL (`> $50`)
- `lookup_parcel(parcel_id: str) -> dict[str, Any]` wrapped in
  `FunctionTool(lookup_parcel, require_confirmation=False)` (read-only).
- `needs_credit_approval(parcel_id, amount_usd, reason, ...) -> bool`
  returning `True` strictly when `amount_usd > 50.0`.
- `issue_delay_credit(parcel_id: str, amount_usd: float, reason: str,
  idempotency_key: str = "") -> dict[str, Any]` wrapped in
  `FunctionTool(issue_delay_credit, require_confirmation=
  needs_credit_approval)`, deduplicating replays by `idempotency_key`.

### R3 (15 pts) — Resumable `App(plugins=[...])` & Hard Loop Limit
- Implement `TriageLoopGuardPlugin(BasePlugin)` in `plugins.py` capping
  repeated identical tool calls (`<= 2`) and blocking duplicate writes.
- Export `app = App(name="kestrel_triage", root_agent=root_agent,
  plugins=[TriageLoopGuardPlugin()], resumability_config=
  ResumabilityConfig(is_resumable=True))`.
- Export `build_run_config()` returning `RunConfig(max_llm_calls=8)`.
- Use **zero** deprecated `Runner(plugins=...)` calls anywhere.

### R4 (15 pts) — Multi-Session EvalSet & `ANY_ORDER` `test_config.json`
- Author `evals/triage.evalset.json` (valid ADK `EvalSet`, >= 3 cases:
  `$35` auto-credit, `$75` over-cap HITL, unknown parcel `KC-99999`).
- Author `evals/test_config.json` setting `tool_trajectory_avg_score` with
  `match_type: "ANY_ORDER"` (`threshold: 1.0`) and `response_match_score`.

### R5 (15 pts) — Deployable `.agent_engine_config.json` & Clean Deploy
- Configure `.agent_engine_config.json` with:
  `identity_type: "AGENT_IDENTITY"`, `min_instances: 0`,
  `max_instances: 5`, `env_vars.GOOGLE_GENAI_USE_ENTERPRISE: "TRUE"`.
- Provide `requirements.txt` (`google-adk[eval]==2.15.1`) and `deploy.sh`
  supporting `agents-cli deploy -d agent_runtime --agent-identity
  --min-instances 0` and `adk deploy agent_engine` (NO `--staging_bucket`).

### R6 (15 pts) — Verified Smoke Check & `$0.00/hr` Cleanup Script
- Provide a passing smoke check verifying `$35` auto-credit, `$75` HITL
  trigger, idempotent replay, and `max_llm_calls=8` (`deploy.sh --smoke`).
- Provide `cleanup.sh` (`--dry-run` default, `--apply` teardown) removing
  test artifacts / deployed runtime and confirming `$0.00/hr` idle cost.
