# Module 6 · Lesson 6.1 — MCP Up Close: Clients, Servers, Transports & Authorization

Standalone local wire-trace lab and exam study card for **Google Cloud Certified Professional Agentic Architect — Exam Section 3.3**. Runs 100% locally on Python 3.12+ standard library only (`127.0.0.1`, `$0.00` cloud cost, zero third-party packages).

## Included Files

- `kestrel_stdio_server.py` — Minimal real JSON-RPC 2.0 `stdio` MCP server exposing `lookup_parcel` (plus `resources/list`, `prompts/list`, dual-era `2025-11-25` `initialize` + `2026-07-28` `server/discover`, strict `stderr` diagnostic logging, and a `--corrupt-stdout-demo` flag reproducing the `stdout` framing trap).
- `kestrel_http_server.py` — Minimal real `2026-07-28` stateless Streamable HTTP MCP server (`POST /mcp`, `/.well-known/oauth-protected-resource`, `/auth/token` PKCE `S256` simulator) on `127.0.0.1`: enforces `MCP-Protocol-Version`, stateless mode (`MCP-Session-Id=<NONE>`), `Origin` DNS-rebinding `403`, RFC 9728 `401 + WWW-Authenticate`, RFC 8707 `aud` validation (`403 invalid_audience`), `200 OK` JSON and per-request SSE (`X-Accel-Buffering: no`), and `downstream_token_passthrough = False`.
- `trace_mcp_wire.py` — Live Host + Client wire tracer (`--transport stdio | http | auth-flow | all`) spawning real local MCP servers and printing clean wire traces.
- `test_mcp_wire_trace.py` — 6 standard-library unit tests verifying `stdio` lifecycle + `stderr` isolation + `stdout` corruption trap, Streamable HTTP JSON/SSE/`Origin` guards, OAuth 2.1 + RFC 9728 + RFC 8707 (`401 -> 403 -> 200`), and exam-card formatting.
- `mcp-architecture-transports-auth-card.md` — Exam Section 3.3 quick-reference card covering Host/Client/Server boundaries, `2026-07-28` vs `2025-11-25` lifecycles, all 3 transports, OAuth 2.1 vs Google Cloud IAM (`roles/mcp.toolUser` + OIDC/ADC), and the four named exam traps.
- `cleanup.sh` — Local cleanup utility (`--dry-run` / `--apply`) removing `__pycache__` only and confirming `$0.00/hr` idle cost.

## Quick Start

Run any command locally with Python 3.12+ (no external packages or cloud credentials required):

```bash
# 1. Trace local stdio JSON-RPC 2.0 frames + stderr log isolation
python3 trace_mcp_wire.py --transport stdio

# 2. Trace stateless 2026-07-28 Streamable HTTP (JSON + per-request SSE)
python3 trace_mcp_wire.py --transport http

# 3. Run the live OAuth 2.1 + RFC 9728 + RFC 8707 handshake (401 -> 403 -> 200)
python3 trace_mcp_wire.py --transport auth-flow

# 4. Run all three traces back to back
python3 trace_mcp_wire.py --transport all

# 5. Execute the 6-test verification suite
python3 test_mcp_wire_trace.py -v

# 6. Check local cleanup (zero cloud resources created)
./cleanup.sh --dry-run
```

## Key Section 3.3 Boundaries

- **Roles:** MCP **Host** owns LLM context, user consent, and policy; each MCP **Client** maintains a strict **1:1** connection to one MCP **Server** (model-controlled **Tools**, app-controlled **Resources**, user-controlled **Prompts**).
- **Transports:** Local **`stdio`** for single-user workstations (`stderr` for logs, OS env auth); stateless **Streamable HTTP** (`POST /mcp`, `2026-07-28` stateless core) for autoscaling Cloud Run / GKE; legacy **`2024-11-05` HTTP+SSE** (`/sse` + `/messages`) is deprecated.
- **Authorization:** Remote HTTP MCP servers act as **OAuth 2.1 Resource Servers** (validate tokens, never mint) implementing **RFC 9728** (`401` + `WWW-Authenticate: Bearer resource_metadata=...`), **PKCE `S256`**, **RFC 8707 Resource Indicators** (`aud` binding blocking replay), and **zero Token Passthrough**; Google Cloud service-to-service managed MCP uses IAM `roles/mcp.toolUser` + OIDC/ADC.
