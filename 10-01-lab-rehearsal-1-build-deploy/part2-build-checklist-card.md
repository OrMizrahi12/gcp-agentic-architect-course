# Part 2 Build & Deploy Time-Boxing Checklist (45-Minute Clock)

## 1. The 45-Minute Time-Boxing Framework
| Window    | Milestone                    | Must Be True Before Moving On |
|-----------|------------------------------|-------------------------------|
| 00-05 min | Brief & Env Preflight        | 6 reqs listed, project set    |
| 05-20 min | Build Pipeline, HITL, Limits | R1-R3 import + pass smoke     |
| 20-30 min | Evalset & Local Tests        | R4 schema + ANY_ORDER green   |
| 30-40 min | Deploy + Smoke Query         | Deploy starts BY MIN 30!      |
| 40-45 min | Requirement Audit & Hygiene  | Every brief bullet verified   |

## 2. Requirement-First Audit Grid (ADK 2.15.1 + Agents CLI 1.16.0)
| Req | What to Verify Live Before Submitting                              |
|-----|--------------------------------------------------------------------|
| R1  | SequentialAgent + tiered models (3.5-flash-lite / 3.8-flash)       |
|     | + output_key chaining ({triage_ticket}, {credit_decision})         |
| R2  | Typed tools + FunctionTool(require_confirmation=predicate > $50)   |
|     | + idempotency_key on mutating tools (resume is at-least-once!)     |
| R3  | App(plugins=[BasePlugin], resumability_config=ResumabilityConfig   |
|     | (is_resumable=True)) + RunConfig(max_llm_calls=8); NO Runner(plug) |
| R4  | Multi-case .evalset.json + test_config.json (ANY_ORDER match)      |
| R5  | .agent_engine_config.json: AGENT_IDENTITY, min=0, max=5,           |
|     | env_vars.GOOGLE_GENAI_USE_ENTERPRISE=TRUE; NO --staging_bucket     |
| R6  | Smoke query passes ($35 auto + $75 HITL) + cleanup ready           |

## 3. Two Verified Agent Runtime Deploy Commands (2026-11-26)
- Agents CLI (1.16.0):
  agents-cli deploy -d agent_runtime --agent-identity \
    --min-instances 0 --max-instances 5 \
    --env-vars GOOGLE_GENAI_USE_ENTERPRISE=TRUE
- ADK CLI (2.15.1 — NEVER pass deprecated --staging_bucket):
  adk deploy agent_engine --project="$PROJECT_ID" \
    --region=us-central1 --display_name=kestrel-triage-rehearsal .

## 4. Four Named Part 2 Exam-Clock Mistakes
1. Coding before reading every requirement:
   Skipping the 5-minute brief read forces painful mid-lab refactors when
   HITL, resumability, or output_key names show up in bullet 5.
2. Waiting until minute 40 to run deploy:
   Agent Runtime container builds take 4-7 minutes; always kick off your
   first deploy by minute 30 so you have time to fix errors and smoke-test.
3. Reaching for deprecated APIs under clock pressure:
   Runner(plugins=...) and adk deploy --staging_bucket trigger deprecation
   failures; wire plugins on App(...) and set GOOGLE_GENAI_USE_ENTERPRISE.
4. Polishing prompts instead of checking graded requirements:
   Automated Part 2 graders verify configs, evalsets, identities, and live
   endpoints — run a requirement-first check before tuning prose.

## 5. Practice Lab vs Real Part 2 Lab Teardown Rule
- Own Google Cloud project (rehearsal): run ./cleanup.sh --apply so idle
  spend stays at $0.00/hr.
- Real Google Skills Part 2 exam lab: NEVER delete your deployed runtime
  before the lab grader finishes checking your live resources!
