# Lesson 9.2 — OAuth 2.0 for Tool Calls: Two-Legged and Three-Legged

This folder contains the standalone local OAuth 2.0 workbench, real `google-adk` (`2.15.1`) `AuthConfig` / `AuthHandler` / `OAuth2CredentialExchanger` tool definitions, Exam Section `5.1` quick-reference card, cleanup script, and unit test suite for **Lesson 9.2: OAuth 2.0 for tool calls: two-legged and three-legged** in the *Google Cloud Certified Professional Agentic Architect* course.

Every Google Cloud Agent Identity auth manager API path (`gcloud agent-identity auth-providers create`, regional only, `roles/agentidentity.user`, `/oauthcallback` redirect URI, `FinalizeCredentials` + `consent_nonce`, 30-day soft-delete), `google-adk==2.15.1` auth behavior (`AuthConfig`, `OAuth2`, `AuthCredential`, `AuthHandler` secret stripping and mandatory PKCE `S256`, `GcpAuthProvider` registration in `AdkApp.set_up()`), and MCP `2026-07-28` Token Passthrough ban with RFC 8707 audience binding was verified live against official documentation on **November 26, 2026**.

## Files in this kit

- [`adk_oauth_tools.py`](adk_oauth_tools.py) — Real `google-adk==2.15.1` `AuthConfig`, `OAuth2`, `AuthCredential`, `AuthenticatedFunctionTool`, and `AuthHandler` definitions for `fetch_carrier_hub_status` (**2LO `client_credentials`**) and `read_customer_delivery_notes` (**3LO `authorization_code` + PKCE `S256`**), with stdlib fallback when ADK is not installed.
- [`oauth_flow_lab.py`](oauth_flow_lab.py) — Runnable local mock OAuth 2.0 Auth Provider + protected resource API on `127.0.0.1` ephemeral port (`--step 2lo | 3lo | confused-deputy | selector | all`) proving 2LO autonomous hub status (`200 OK`), 3LO + PKCE `S256` user ACL enforcement (`Alice 200 OK`, `Bob 403 FORBIDDEN`), RFC 8707 Token Passthrough rejection (`401 INVALID_AUDIENCE`), tampered PKCE verifier rejection (`400 invalid_grant`), and the 5-case Exam Section `5.1` decision selector.
- [`oauth-2lo-3lo-card.md`](oauth-2lo-3lo-card.md) — One-page Exam Section `5.1` field card covering the 4-model comparison table (`2LO`, `3LO + PKCE S256`, native `Agent Identity ADC/mTLS`, `Agent Identity OIDC ID`), Google Cloud Auth Manager & ADK `2.15.1` hooks, security hygiene, and 4 named exam traps.
- [`cleanup.sh`](cleanup.sh) — Clears local `__pycache__` and `.pytest_cache` (`--dry-run` / `--apply`), prints the optional `gcloud agent-identity auth-providers delete` command (30-day soft-delete), and confirms `$0.00/hr` idle cloud cost.
- [`test_oauth_tools.py`](test_oauth_tools.py) — 7 unit tests verifying ADK schemas & secret redaction, non-`S256` rejection, live 2LO exchange, live 3LO + PKCE `S256` & Bob `403` ACL guard, tampered PKCE & single-use code replay rejection, Token Passthrough `401` & wrong scope `403`, all 5 selector verdicts, line-width hygiene, `cleanup.sh` syntax, and zero leaks.

## Quick start (local, `$0.00`)

Works out of the box with Python 3 standard library only, or with `google-adk==2.15.1` via `uv`:

```bash
# 1. Inspect both Kestrel Dispatch OAuth 2.0 tool definitions
python3 adk_oauth_tools.py

# 2. Run Step 1: Two-Legged OAuth (2LO client_credentials) as the agent
python3 oauth_flow_lab.py --step 2lo

# 3. Run Step 2: Three-Legged OAuth (3LO + PKCE S256) with per-user ACLs
python3 oauth_flow_lab.py --step 3lo

# 4. Run Step 3: Confused Deputy (403), RFC 8707 Token Passthrough (401), and PKCE tamper (400) guards
python3 oauth_flow_lab.py --step confused-deputy

# 5. Run Step 4: Exam Section 5.1 5-scenario OAuth decision selector
python3 oauth_flow_lab.py --step selector

# 6. Read the one-page Exam Section 5.1 field card
cat oauth-2lo-3lo-card.md

# 7. Run all 7 unit tests (stdlib Python 3, or with google-adk==2.15.1)
python3 -m unittest test_oauth_tools.py -v
# Optional with ADK installed:
# uv run --with "google-adk==2.15.1" --with pytest pytest -v test_oauth_tools.py

# 8. Dry-run cleanup and confirm $0.00/hr idle cost
./cleanup.sh --dry-run
```

## Cost & cleanup

- **Execution cost:** `$0.00` (local `127.0.0.1` ephemeral mock server; zero cloud resources provisioned).
- Run `./cleanup.sh --apply` to remove local `__pycache__` / `.pytest_cache` directories.
- If you later create a cloud Auth Provider with `gcloud agent-identity auth-providers create`, delete it with `gcloud agent-identity auth-providers delete NAME --location=us-west1 --project=PROJECT_ID` (enters a 30-day soft-delete state).

## Official documentation (verified 2026-11-26)

- **Agent Identity Auth Manager Overview:** https://docs.cloud.google.com/iam/docs/auth-manager-overview
- **Authenticate Using 2-Legged OAuth (Agent Identity API):** https://docs.cloud.google.com/iam/docs/auth-with-2lo-v2
- **Authenticate Using 3-Legged OAuth (Agent Identity API):** https://docs.cloud.google.com/iam/docs/auth-with-3lo-v2
- **Manage Auth Providers (Update, Disable, Soft-Delete):** https://docs.cloud.google.com/iam/docs/manage-auth-providers-v2
- **Agent Identity Overview & Auth Models:** https://docs.cloud.google.com/iam/docs/agent-identity-overview
- **Authenticate Using an Agent's Own Identity (Google Cloud APIs):** https://docs.cloud.google.com/iam/docs/auth-agent-own-identity
- **Authenticate to External Services Using OIDC ID Tokens:** https://docs.cloud.google.com/iam/docs/auth-agent-own-identity-external
- **Troubleshoot Auth Manager:** https://docs.cloud.google.com/iam/docs/troubleshoot-auth-manager
- **Compare Agent Identity and Service Accounts:** https://docs.cloud.google.com/iam/docs/compare-agent-identity-service-accounts
- **Agent Development Kit (ADK) — Tool Authentication:** https://adk.dev/tools-custom/authentication/
- **MCP Security Best Practices (2026-07-28 — OAuth 2.1, PKCE S256, RFC 8707, Token Passthrough Ban):** https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices
