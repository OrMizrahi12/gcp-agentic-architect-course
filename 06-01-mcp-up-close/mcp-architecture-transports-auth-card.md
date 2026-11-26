# Exam Card 6.1: MCP Architecture, Transports & Authorization (Exam 3.3)
Spec: 2026-07-28 (latest) + 2025-11-25 dual-era · Verified 2026-11-26

## 1. Roles & Security Boundaries (Host -> Client -> Server)
| Role       | Owns & Controls                                            |
|------------|------------------------------------------------------------|
| MCP Host   | AI app (ADK Runner, Antigravity, Gemini Enterprise); owns  |
|            | LLM context, user consent, security policy, spawns clients |
| MCP Client | 1:1 protocol connector inside Host for ONE MCP Server;     |
|            | routes JSON-RPC 2.0 messages and isolates server boundaries|
| MCP Server | Independent local/remote service exposing 3 primitives:    |
|            | Tools (model), Resources (app), Prompts (user-controlled)  |

## 2. Wire-Level JSON-RPC 2.0 Lifecycle
- Classic / Dual-era (2025-11-25): initialize -> notifications/initialized
  -> tools/list -> tools/call -> result (content + structuredContent +
  isError).
- Modern Stateless Core (2026-07-28, used by Google Cloud remote MCP):
  NO initialize handshake and NO MCP-Session-Id; every request carries
  _meta (protocolVersion + clientCapabilities) + MCP-Protocol-Version
  header; optional server/discover replaces up-front handshake; long-lived
  updates use subscriptions/listen; server input uses InputRequiredResult.

## 3. Transports Comparison (Exam Core)
| Transport       | Channel & Endpoint    | Scaling & Auth                |
|-----------------|-----------------------|-------------------------------|
| stdio           | Subprocess stdin/out  | Single-user local dev only;   |
|                 | (logs strictly stderr)| OS env vars, NOT HTTP OAuth   |
| Streamable HTTP | Single POST /mcp      | Remote standard; stateless    |
| (2026-07-28)    | (JSON or request SSE) | scales across Cloud Run / GKE |
| HTTP+SSE (old)  | Dual /sse + /messages | DEPRECATED (2024-11-05);      |
|                 | (stateful connection) | breaks autoscaling replicas   |

## 4. Authorization Architecture (OAuth 2.1 vs Google Cloud IAM)
- MCP Server = OAuth 2.1 Resource Server (validates tokens, never mints).
- 401 Unauthorized + WWW-Authenticate: Bearer resource_metadata=... points
  client to RFC 9728 /.well-known/oauth-protected-resource (discovers AS).
- OAuth 2.1 + PKCE (S256 mandatory) + Client ID Metadata Documents (DCR
  deprecated in 2026-07-28).
- RFC 8707 Resource Indicators: client sends canonical server URI in
  resource=...; server checks aud == its own URI (blocks token replay).
- Token Passthrough FORBIDDEN: server must NEVER forward inbound client
  tokens verbatim to downstream APIs (blocks confused-deputy attacks).
- Google Cloud S2S contrast: managed Google Cloud MCP servers use IAM
  roles/mcp.toolUser + OIDC/ADC; custom Cloud Run uses roles/run.invoker.

## 5. Four Named Section 3.3 Exam Traps
1. Printing logs to stdout in a stdio server: corrupts JSON-RPC framing;
   always write server diagnostics to stderr only.
2. Deploying legacy HTTP+SSE (or stateful sessions) on autoscaling Cloud
   Run / GKE: fails across replicas; use stateless Streamable HTTP (/mcp).
3. Forwarding an inbound client Bearer token verbatim to a downstream API
   (token passthrough): violates RFC 8707 audience boundaries and enables
   confused-deputy attacks.
4. Picking MCP when independent peer agents need long-running stateful
   tasks and opaque collaboration: use MCP for tools/data, A2A for peers.
