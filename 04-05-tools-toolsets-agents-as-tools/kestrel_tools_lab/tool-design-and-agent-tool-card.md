# ADK Tools, Toolsets, and AgentTool — Exam Reference Card (L4.5)

Verified live against `adk.dev` & `google-adk 2.15.1` (`2026-11-26`).

## 1. Choose the Right Tool Mechanism

| Mechanism | ADK Import (Python 2.x) | Control Flow | Best Fit |
|---|---|---|---|
| Function tool + `ToolContext` | `from google.adk.tools import ToolContext` | Runs Python code, returns dict to caller | Custom business rules, state (`temp:`/`state`) |
| `OpenAPIToolset` (`BaseToolset`) | `from google.adk.tools.openapi_tool import OpenAPIToolset` | Generates `RestApiTool` per OpenAPI op | Existing REST APIs; filter with `tool_filter` |
| `AgentTool` (agent as a tool) | `from google.adk.tools import AgentTool` | **Caller keeps control**; child returns result | Scoped specialist, model tiering, built-in wrap |
| `sub_agents` (`transfer_to_agent`) | `Agent(..., sub_agents=[...])` | **Hands conversation control** to child | Multi-turn specialist takeover (Module 6) |

*(Canonical OpenAPI path `google.adk.tools.openapi_tool.openapi_spec_parser.openapi_toolset` is equivalent to `google.adk.tools.openapi_tool`.)*

## 2. Tool Design Checklist (So the Model Calls Tools Correctly)

- **Clear, non-overlapping verbs:** `get_parcel_status`, `get_hub_delay`, `check_refund_cap` — never vague `do_parcel_stuff`.
- **Simple types + real defaults:** Prefer `str`, `int`, `float`, `bool`, enums/patterns; omit `*args`/`**kwargs` (ADK ignores them).
- **Concise Google-style docstrings:** ADK sends the whole docstring as the tool's top-level `description`, so list every arg and unit cleanly without bloating prompt tokens.
- **Structured dict returns:** Return `{"status": "ok" | "error", ...}` with actionable `error_message` so the LLM can recover cleanly.
- **Filter large specs:** Always pass `tool_filter=[...]` or a `ToolPredicate` to `OpenAPIToolset` / `BaseToolset` to avoid context bloat and hide `DELETE`/admin routes.
- **SSRF & Auth on `OpenAPIToolset`:** Configure `auth_scheme` + `auth_credential` (e.g., `token_to_scheme_credential`); keep `allow_private_network_access=False` (default) for public APIs so loopback and cloud metadata IPs stay blocked.
- **Async for parallel execution:** Define I/O function tools as `async def` so ADK can execute independent tool calls concurrently; a sync `def` tool blocks parallel siblings.

## 3. AgentTool Options (`google-adk 2.15.1`)

- `skip_summarization=True` — skips caller re-summarization when the child output is already user-ready.
- `include_plugins=True` (default) — inherits parent runner plugins/tracing; `False` isolates child execution.
- `propagate_grounding_metadata=True` — copies grounding citations into `temp:_adk_grounding_metadata`.
- ADK 2.x note: `sub_agents` also supports collaborative `mode="single_turn"` (Module 6), while `AgentTool` remains required for isolated runs and built-in tool wrappers.

## 4. Four Named Section 3.1 Exam Traps

- **TRAP 1 — `AgentTool` vs `sub_agents` transfer:** Picking `sub_agents` when the coordinator must stay in control and synthesize a multi-tool reply hands the whole conversation to the child instead of returning a result.
- **TRAP 2 — Raw `OpenAPIToolset` without `tool_filter`:** Loading a 60-endpoint OpenAPI spec unfiltered floods the context window, degrades tool accuracy, and exposes destructive `DELETE` routes; always narrow via `tool_filter` (using `snake_case` `operationId` names).
- **TRAP 3 — Built-in tool single-tool limit:** Mixing `google_search`, `VertexAiSearchTool`, or `BuiltInCodeExecutor` directly with custom functions in one `Agent` fails by default. Fix universally by wrapping the single-tool agent in `AgentTool` (or opt-in `GoogleSearchTool(bypass_multi_tools_limit=True)` — never the default `google_search` singleton).
- **TRAP 4 — `Optional[T]` without default & leaking `ToolContext`:** Annotating `tracking_id: Optional[str]` with no default leaves the argument **required** in ADK's schema; conversely, typing `tool_context: ToolContext` is auto-injected and hidden from the LLM — never ask the model to supply session state manually.
