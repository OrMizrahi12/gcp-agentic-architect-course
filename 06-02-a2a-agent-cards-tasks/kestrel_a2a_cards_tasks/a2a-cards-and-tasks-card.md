# Exam Card: Lesson 6.2 — A2A: Agent Cards & Tasks (Section 3.3)

## 1. Agent Card Discovery & A2A v1.0 Schema
- Standard URI  : GET /.well-known/agent-card.json (RFC 8615)
- Legacy trap   : /.well-known/agent.json -> HTTP 404 in A2A v1.0 / ADK
- Extended card : capabilities.extendedAgentCard=true -> call
                  GetExtendedAgentCard after auth for sensitive skills
- Key fields    : name, description, version, supportedInterfaces[]
                  (url, protocolBinding: JSONRPC|GRPC|HTTP+JSON,
                  protocolVersion), capabilities (streaming,
                  pushNotifications, extendedAgentCard, extensions),
                  defaultInputModes, defaultOutputModes,
                  securitySchemes, securityRequirements, skills[]
- ADK 2.15.1    : to_a2a(agent, port=8001) returns Starlette ASGI app
                  (auto-generates card via AgentCardBuilder or loads
                  custom AgentCard). Host/port only set card URL!
- Multi-agent   : adk api_server --a2a reads local agent.json per folder
                  and serves /a2a/<agent>/.well-known/agent-card.json.

## 2. Core A2A Objects (Opaque Peer Boundary)
| Object   | Purpose in A2A v1.0                                      |
|----------|----------------------------------------------------------|
| Message  | Turn-by-turn exchange (ROLE_USER / ROLE_AGENT) + Parts   |
| Part     | Unified content: text, raw (base64), url, or data (JSON) |
| Task     | Stateful unit of work tracked by taskId + contextId      |
| Artifact | Tangible deliverable output attached to a Task           |

## 3. A2A Task State Machine (8 States)
| Category    | States                                  | Resumable?   |
|-------------|-----------------------------------------|--------------|
| In-Flight   | SUBMITTED, WORKING                      | Active       |
| Interrupted | INPUT_REQUIRED, AUTH_REQUIRED           | YES: same    |
|             | (non-terminal pause for data or OAuth)  | taskId + ctx |
| Terminal    | COMPLETED, FAILED, CANCELED, REJECTED   | NO: -32004   |
|             | (immutable once reached)                | start new ID |

- Resume interrupted task : pass SAME taskId + SAME contextId.
- Refine completed task   : omit taskId, keep SAME contextId, pass
                            referenceTaskIds=[old_task_id].
- Streaming vs Push       : SendStreamingMessage (SSE, active HTTP) vs
                            CreateTaskPushNotificationConfig (webhook
                            POST for hours/days + GetTask follow-up).

## 4. Opacity Principle & MCP vs A2A Preview (L6.3)
- Opacity : Peer agents NEVER share internal memory, system prompts, or
            private tools — only Agent Cards, Messages, Tasks, Artifacts.
- MCP     : Vertical — connects ONE agent to tools, databases, and APIs.
- A2A     : Horizontal — connects independent peer agents across teams.

## 5. Four Named Section 3.3 Exam Traps
1. Querying legacy /.well-known/agent.json instead of
   /.well-known/agent-card.json (404 on A2A v1.0 / a2a-sdk 1.3+).
2. Sending a follow-up message to a COMPLETED terminal taskId -> server
   rejects with -32004 UNSUPPORTED_OPERATION (open a new taskId in the
   same contextId instead).
3. Assuming AgentCard securitySchemes enforce auth automatically in ADK
   AgentCardBuilder (metadata only — enforce at IAM / Gateway / server).
4. Confusing A2A peer-agent opacity with local sub-agents that share
   in-process session state, or using MCP for peer-agent collaboration.
