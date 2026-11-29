# Exam Section 5.2 Card — Human in the Loop (HITL)

Verified live against Google Cloud docs & google-adk==2.15.1 (2026-11-26).

## 1. Pro-Code & Low-Code Approval Map (<= 76 cols)

| Surface | Approval Mechanism | Pause State |
|---|---|---|
| ADK Tool Confirm | FunctionTool / ToolContext | adk_request_confirmation |
| ADK 2.0 Graph | @node yields RequestInput | adk_request_input |
| A2A Remote Agent | LongRunning / TaskUpdater | TASK_STATE_INPUT_REQUIRED |
| App Integration | Approval / Suspend task | SUSPENDED (resolve/lift) |
| Cloud Workflows | create + await_callback | ACTIVE (zero polling) |
| Gemini Enterprise | WB Approval & Request info | Needs Review (Runs tab) |
| CX Agent Studio | end_session(escalated) | Live-agent handoff |

### Exam Selection Cues by Surface
- ADK Tool Confirm : Per-tool gate; predicate >$50; custom audit payload.
- ADK 2.0 Graph    : Zero-LLM DAG pause; 0 upstream re-runs on resume.
- A2A Remote Agent : Cross-agent pause; resume same taskId + contextId.
- App Integration  : Approval=email+UI+isApproved bool; Suspend=31d str.
- Cloud Workflows  : IAM callback URL (workflows.callbacks.send), 12h def.
- Gemini Enterprise: Visual Approval/Request info; writes need review.
- CX Agent Studio  : end_session(session_escalated=True), Guardrails,
  Handoff rules, and before_tool_callback (no PNA in Python callbacks).

## 2. ADK 2.15.1 Tool Confirmation & Resumability Facts

- Boolean gate: FunctionTool(fn, require_confirmation=True) auto-pauses
  and auto-rejects when confirmed=False (zero tool side effects).
- Dynamic predicate: require_confirmation=needs_manager_approval executes
  safe calls (<= $50) immediately and pauses high-impact calls (> $50).
- Custom payload: tool_context.request_confirmation(hint=..., payload=...)
  collects audit fields (approver, ticket_id); tool MUST check BOTH
  `if not conf:` AND `if not conf.confirmed:`.
- Resumability: App(..., resumability_config=ResumabilityConfig(
  is_resumable=True)) + pass same invocation_id on /run_sse resume.
  Resumed tools are at-least-once -> always enforce idempotency_key!
- Known limitation (adk.dev, 2026-11-26): ADK tool confirmation does NOT
  support DatabaseSessionService or VertexAiSessionService. Use ADK 2.0
  Graph RequestInput, Cloud Workflows callbacks, or App Integration for
  durable multi-hour approvals across stateless Cloud Run replicas.

## 3. Four Named Exam Section 5.2 Traps

1. Approval fatigue: Gating read-only tools (lookup_parcel) trains
   operators to rubber-stamp every modal and miss real high-risk writes.
2. Prompt-only guardrail: Writing "ask the user before refunding" in the
   system prompt is non-deterministic and bypassed by prompt injection.
3. Stateless session loss: Running paused approvals on Cloud Run with
   InMemorySessionService or without ResumabilityConfig drops state.
4. App Integration vs Cloud Workflows: App Integration uses an Approval
   task (email + Console UI + suspensions.resolve -> isApproved bool);
   Cloud Workflows uses events.create_callback_endpoint + await_callback
   (authenticated HTTP webhook with zero idle polling cost).
