# Section 3.3 Decision Card: ADK 2.0 Graph Workflows

Verified against `google-adk 2.15.1` and `adk.dev` (`2026-11-26`).

## Orchestration Pattern Matrix (Exam Section 3.3)

| Pattern | Control | Mixed Fn+Agent | Join Barrier | HITL Pause |
|---|---|---|---|---|
| LLM Coordinator (L6.4) | Model | Tools only | No | Tool confirm |
| Template Agents (L6.5) | Fixed | Sub-agents | Parallel end | No node |
| ADK Graph Workflow | Code DAG | Native nodes | JoinNode | RequestInput |
| ADK Dynamic Workflow | Python | ctx.run_node | asyncio | Resume/rerun |
| LangGraph on Runtime | Graph | Python/LC | Reducers | Interrupts |

*Template agents (`SequentialAgent`, `ParallelAgent`, `LoopAgent`) are
deprecated in ADK 2.0 in favor of `Workflow`, yet still work and stay in
the exam guide. Use `LanggraphAgent` on Agent Runtime when migrating an
existing LangGraph codebase; use ADK 2.0 `Workflow` for greenfield GCP.*

## ADK 2.0 Graph Primitives (`google-adk 2.15.1`)

- **Nodes:** Plain functions (`FunctionNode`), `@node(retry_config=...,
  timeout=...)`, `BaseTool`, and `Agent` (`LlmAgent`, default `single_turn`;
  `chat` mode is only valid directly after `START`).
- **Fan-out & Join:** Tuple `(a, b, c)` fans out concurrently; `JoinNode`
  waits for all predecessors and emits `{node_name: output}`.
- **Conditional routes:** Return `Event(route="KEY", output=..., state=...)`
  and map routes with a dict in `edges` plus `DEFAULT_ROUTE`.
- **Event channels:** `output` passes data to the next node (max one per
  run); `message` shows user text; `state` persists lightweight session
  fields across nodes and HITL pause/resume.
- **Human input node:** `yield RequestInput(interrupt_id, message, payload,`
  `response_schema)` pauses with zero LLM calls (`adk_request_input`).
  Default `rerun_on_resume=False` sends the reply straight to the next node.

## Four Named Section 3.3 Exam Traps

1. **Unjoined parallel branches:** Ending two parallel branches without a
   `JoinNode` triggers `WorkflowConfigurationError` ("multiple terminal
   nodes produced output") or runs synthesis with partial evidence.
2. **Prompting an LLM for hard policy routing:** Asking a coordinator prompt
   to enforce a `$50` cap invites drift; use a deterministic function router
   emitting `Event(route=...)` plus `DEFAULT_ROUTE`.
3. **In-memory sessions across a multi-hour HITL pause:** ADK rehydrates
   completed graph nodes from persisted session events. Using
   `InMemorySessionService` on autoscaling runtimes loses the paused
   checkpoint; use `VertexAiSessionService` or `DatabaseSessionService`.
4. **Swallowing `BaseException` or assuming `RequestInput` reformats:**
   Catching `BaseException` traps `NodeInterruptedError` and breaks HITL
   pauses; `response_schema` validates structure, never reformats free text.
