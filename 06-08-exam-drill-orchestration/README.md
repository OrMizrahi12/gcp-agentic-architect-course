# Lesson 6.8 — Exam Drill: Orchestration

Module 6 capstone drill covering **Exam Guide Section 3.3** (MCP Wire & OAuth 2.1, A2A v1.0 Agent Cards & Task Lifecycle, Remote A2A on Agent Runtime vs. MCP vs. Local Sub-Agent, ADK `2.15.1` Handoff Modes, Deterministic Workflow Agents vs. ADK 2.0 Graph `Workflow` + `JoinNode` + `RequestInput`, and Multi-Team Fleet Governance + IAM Evaluation Order). All architectural rules and API behaviors are verified against official MCP `2026-07-28`, A2A `v1.0.1`, ADK `2.15.1`, and Google Cloud documentation (`2026-11-26`).

## Files in This Kit

- **`section3_3_drill.py`** — Self-contained Python 3 standard-library interactive terminal drill (no cloud account or external packages required). Walks through 5 original Section 3.3 exam scenarios across 6 structured elimination stages (`READ` → `CONSTRAINT` → `ELIM 1..3/3` → `VERIFIED`) plus a final `5 / 5` trap scorecard.
- **`section3-3-elimination-sheet.md`** — Printable and terminal-friendly four-layer Section 3.3 quick reference, all five named Section 3.3 traps, and the full 5-question / 20-option elimination rubric with primary-source documentation links.

## Running the Drill Locally

```bash
# Interactive mode (Enter/Space: next | b: back | 1-5: jump to question | s: scorecard | q: quit)
python3 section3_3_drill.py

# Non-interactive automated preview
python3 section3_3_drill.py --auto-preview --delay 0.8

# Print the terminal-sized quick-reference tables
sed -n '11,31p' section3-3-elimination-sheet.md   # Layers 1 & 2 (Protocols & Handoffs)
sed -n '33,55p' section3-3-elimination-sheet.md   # Layers 3 & 4 (Control Flow & Fleet Policy)
```

## Four-Layer Elimination Stack

1. **Layer 1 — Protocols (`MCP` vs. `A2A` vs. Local Sub-Agent):** MCP `2026-07-28` stateless Streamable HTTP (`POST /mcp`, `server/discover`, `MCP-Protocol-Version`; `2024-11-05` HTTP+SSE deprecated; `stdio` local-only with `stderr` logs; OAuth 2.1 RS + PKCE `S256` + RFC 9728 + RFC 8707 `aud`; Token Passthrough forbidden) vs. A2A `v1.0.1` horizontal opaque peers (`/.well-known/agent-card.json`, `agent.json` = `404`; `TASK_STATE_INPUT_REQUIRED` resumes same `taskId`+`contextId`; `TASK_STATE_COMPLETED` throws `-32004`; Agent Runtime `A2aAgent` `HTTP+JSON` + persistent `task_store_builder`; `RemoteA2aAgent` local-only `session.state`; custom engine `query`+`.get` vs. Cloud Run `roles/run.invoker` + OIDC ID token).
2. **Layer 2 — Delegation & Handoff Modes (ADK `2.15.1`):** Default `mode="chat"` strands Turn 2 on specialist (`disallow_transfer_to_parent=True` + `disallow_transfer_to_peers=True` triggers root fallback); `mode="task"` leaf sub-agent auto-injects `_TaskAgentTool` + `finish_task` for Turn-2 user follow-up and automatic return (disabled in `Workflow`); `mode="single_turn"` handles inline parallel calls (recommended over `AgentTool`); reusing one agent across two parents requires `.clone()`.
3. **Layer 3 — Deterministic Control Flow (Workflow Agents vs. ADK 2.0 `Workflow`):** `SequentialAgent` (`{key}` raises `KeyError`, use `{key?}`), `ParallelAgent` (isolated `_BranchPath` histories + ONE shared `session.state` → distinct `output_key`s + outer `SequentialAgent` synthesizer), `LoopAgent` (`max_iterations` defaults `None` → always set hard cap + `actions.escalate = True`) vs. ADK 2.0 `google.adk.workflow.Workflow` + `JoinNode` + `@node(retry_config=...)` + `Event(route=...)` + `DEFAULT_ROUTE` + generator yielding `RequestInput` (`rerun_on_resume=False`, 0 upstream re-runs over `VertexAiSessionService` / `DatabaseSessionService`; `Agent` drops straight in with no `AgentNode`/`HumanInputNode`).
4. **Layer 4 — Fleet Governance & IAM Evaluation Order:** Stage 1 Org-level PAB on `//agents.global.org-ORG_ID...` (Org ONLY — Agent Identity works orgless `proj-` — overrides accidental IAM Allow) → Stage 2 IAM Deny (`mcp.googleapis.com/tools.call` CEL `tool.isReadOnly == false`) → Stage 3 Resource IAM Allow (`roles/agentregistry.viewer` = discovery ONLY, never invoke; `urn:agent:...` catalog-only) → Layer 4 Org Policies & Agent Gateway.
