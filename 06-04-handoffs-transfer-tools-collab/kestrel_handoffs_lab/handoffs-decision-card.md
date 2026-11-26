# Kestrel Handoffs Decision Card — Exam Section 3.3 (ADK 2.15.1)

Verified live against `adk.dev/workflows/collaboration/`,
`adk.dev/workflows/patterns/`, `adk.dev/tools-custom/function-tools/`,
and `google-adk==2.15.1` source (`2026-11-26`).

## 1. Three-Way Delegation Matrix (Kestrel KC-88412 Refund Flow)

| Dimension | Transfer (`chat`) | `AgentTool` | Collab (`task`/`1t`) |
|---|---|---|---|
| Wiring | `sub_agents=[c]` | `AgentTool(c)` | `sub_agents`+`mode` |
| Auto tool | `transfer_to_agent` | `c.name` | `c.name`+`finish_task`* |
| Turn 2 | Specialist (`c`) | `dispatch` | `task`:`c`->`d`;`1t`:`d` |
| Return | Manual transfer | Auto return | `finish_task` / auto |
| History | Shared root | Fresh runner | Isolated sub-branch |
| Parallel | No | Yes | `task`:No / `1t`:Yes |
| Built-in | Pre-G3 clash | Isolated | `single_turn` inline |
| LLM cost | Low multi-turn | +synthesis(`F`) | `task` skips parent |

*`finish_task` is auto-injected only when `mode="task"`.
`AgentTool(..., skip_summarization=True)` skips coordinator synthesis
(saves 1 LLM call) while keeping Turn 2 ownership on `dispatch`.

## 2. When to Pick Each Pattern (Exam Section 3.3 Heuristics)

- **Transfer (`sub_agents`, default `mode="chat"`):**
  Customer should converse directly with one specialist for several turns
  (e.g., open-ended intake or troubleshooting) without paying coordinator
  LLM calls on every reply. Use `disallow_transfer_to_parent=True` and
  `disallow_transfer_to_peers=True` to lock a leaf into `SingleFlow`.
- **`AgentTool(agent=..., skip_summarization=False|True)`:**
  Coordinator must stay the sole brand voice, combine multiple specialists
  in one turn, isolate plugins (`include_plugins=False`), propagate search
  citations (`propagate_grounding_metadata=True`), or wrap a built-in tool
  (`google_search` / `BuiltInCodeExecutor`) in an isolated nested session.
- **Collaborative `mode="task"` (`sub_agents`):**
  Specialist needs 1-2 user clarification turns (like confirming KC-88412)
  AND MUST return control automatically via `finish_task` so `dispatch`
  can finish answering the rest of the user's request in the same turn.
- **Collaborative `mode="single_turn"` (`sub_agents`):**
  ADK 2.x recommended replacement for standard inline `AgentTool` in
  Python: zero user interaction, automatic return, parallel-capable, runs
  inline on an isolated sub-branch of the parent session.

## 3. Four Named Exam Traps (Section 3.3)

1. **Blank `description` on a sub-agent:**
   `AutoFlow` builds the coordinator's transfer menu from each sub-agent's
   `description`. Omit it and the router LLM fails to delegate reliably.
2. **Assuming Turn 2 automatically returns after `transfer_to_agent`:**
   In default `mode="chat"`, Turn 2 routes directly to the specialist until
   it explicitly transfers back — unless `disallow_transfer_to_parent=True`
   (which falls back to `root_agent` on Turn 2) or you use `AgentTool` /
   collaborative `task` (`finish_task`) / `single_turn`.
3. **Sharing one `Agent` instance under two parents without `.clone()`:**
   `BaseAgent` enforces a single-parent tree (`ValidationError: already has
   a parent agent`) for `sub_agents`. Call `specialist.clone()` for reuse.
4. **Setting `mode` on root or nesting sub-agents under `mode="task"`:**
   Collaborative `mode` is strictly for sub-agents under a coordinator;
   `mode="task"` agents must be leaf agents, cannot run in parallel, and
   are disabled inside graph-based `Workflow`s in ADK Python 2.x.
