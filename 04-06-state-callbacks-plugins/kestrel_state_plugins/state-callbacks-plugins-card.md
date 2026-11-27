# ADK State, Callbacks & Plugins Cheat Sheet (Exam Section 3.1)

## 1. Four ADK State Scopes & Prefixes (adk.dev/sessions/state/)
| Prefix   | Example Key            | Lifetime / Persistence             |
|----------|------------------------|------------------------------------|
| (none)   | tracking_id            | Current session only               |
| user:    | user:notify_channel    | All sessions for user_id in app*   |
| app:     | app:refund_cap_usd     | All users & sessions of app_name*  |
| temp:    | temp:lookup_source     | Current invocation only; discarded |

*user: and app: require a persistent SessionService (DatabaseSessionService
or VertexAiSessionService) to survive restarts; InMemory loses on restart.

## 2. Safe State Writes vs Broken Direct Mutation + Templating
- SAFE: ToolContext.state[k] = v  |  CallbackContext.state[k] = v
- SAFE: output_key="last_dispatch_reply" on LlmAgent (auto state_delta)
- SAFE: Event(actions=EventActions(state_delta={...})) + append_event()
- BROKEN: session.state[k] = v outside a context/event -> bypasses
  EventActions.state_delta, breaks DB/managed persistence & audit history!
- Templating: {tracking_id} errors if missing; {user:notify_channel?} is
  optional. Use InstructionProvider(ReadonlyContext) for literal JSON `{}`.

## 3. Six Agent Callbacks — Exact Python Param Names & Return Contract
Rule: Return None -> proceed normally. Return concrete object -> override!
- before_agent_callback(callback_context) -> Content skips agent run
- after_agent_callback(callback_context) -> Content APPENDS extra event
- before_model_callback(callback_context, llm_request) -> LlmResponse skips
- after_model_callback(callback_context, llm_response) -> LlmResponse swaps
- before_tool_callback(tool, args, tool_context) -> dict skips tool (NOTE:
  returning {} ALSO skips the tool; only None lets the tool run!)
- after_tool_callback(tool, args, tool_context, tool_response) -> dict swap

## 4. BasePlugin vs Agent Callback (adk.dev/plugins/)
| Dimension  | BasePlugin (App-wide)         | Agent Callback (Per-agent)  |
|------------|-------------------------------|-----------------------------|
| Scope      | Every agent/sub-agent/tool    | Single configured agent     |
| Registered | App(plugins=[...]) in Python* | Fields on Agent / BaseAgent |
| Precedence | Runs FIRST (short-circuits!)  | Runs SECOND (skipped if cut)|
| Tool param | tool_args / result (kw-only)  | args / tool_response        |
| Best for   | Audit, PII guard, BQ, metrics | Agent-specific business cap |

*In ADK Python 2.x, Runner(plugins=...) is deprecated; pass App to Runner!
Prebuilt: ModelArmorPlugin, BigQueryAgentAnalyticsPlugin, LoggingPlugin.

## 5. Four Named Section 3.1 Exam Traps
- TRAP 1 (Direct session.state mutation): Mutating retrieved session.state
  outside CallbackContext/ToolContext/EventActions drops changes on
  DatabaseSessionService and VertexAiSessionService.
- TRAP 2 (InMemory user:/app: & missing {key?}): InMemorySessionService
  loses user:/app: on restart, and {key} without '?' crashes if unset.
- TRAP 3 (Callback return contract & param names): Returning {} in
  before_tool_callback skips the tool instead of allowing it; renaming
  callback_context/args/tool_context breaks Python keyword dispatch.
- TRAP 4 (Copy-pasting callbacks vs one BasePlugin): Repeating PII or audit
  callbacks on every agent drifts and misses new sub-agents; register one
  BasePlugin on App so it runs BEFORE every agent callback globally.
