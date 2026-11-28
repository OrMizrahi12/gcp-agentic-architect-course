# Exam Section 5.1 Card: OAuth 2.0 Tool Calls (2LO vs 3LO)

## 1. Choosing the Right Tool Auth Model (Checked 2026-11-26)

| Method | Authority | Consent | `sub` | Best Fit |
|---|---|---|---|---|
| 2LO (`client_credentials`) | Agent | No | Agent | Batch, shared APIs |
| 3LO (`auth_code`+PKCE S256) | User | Yes | User | User data, ACLs |
| Agent Identity (ADC/mTLS) | Agent | None | SPIFFE | Native GCP APIs |
| Agent Identity OIDC ID | Agent | None | SPIFFE | External OIDC APIs |

## 2. Google Cloud Auth Manager & ADK 2.15.1 Wiring

- **Auth Manager API:** Use `gcloud agent-identity auth-providers create`
  (Agent Identity API, regional only — never `global`, NOT Preview IAM
  Connectors). Grant `roles/agentidentity.user` to the agent SPIFFE ID.
- **3LO Callback URI:** Register Google's callback on the OAuth client:
  `https://agentidentitycredentials.googleapis.com/v1/projects/PROJECT/`
  `locations/LOCATION/authProviders/NAME/oauthcallback`
- **ADK Hooks:** Configure `AuthConfig(auth_scheme=OAuth2(...),`
  `raw_auth_credential=AuthCredential(...))` or `GcpAuthProviderScheme`.
  In `AdkApp` SDK deploys, register `GcpAuthProvider()` inside `set_up()`.
- **Pause/Resume (3LO):** `tool_context.request_credential(...)` emits
  `adk_request_credential` (secrets stripped); client completes consent
  and sends `FunctionResponse(name="adk_request_credential", ...)`; ADK
  exchanges code + PKCE `S256` verifier and retries the tool call.

## 3. Security Hygiene & Four Named Exam Section 5.1 Traps

- **PKCE `S256`:** Mandatory on 3LO; ADK `AuthHandler` rejects non-`S256`.
- **RFC 8707 + Token Passthrough Ban:** Never forward an upstream token
  for Agent A to Tool B; Tool B must reject wrong `aud` (`401`/`403`).
- **Vault Isolation:** Keep client secrets & refresh tokens in Auth Manager
  or Secret Manager — NEVER in LLM prompts, session text, or code repos.

| # | Exam Trap (Wrong) | Failure -> Right Control |
|---|---|---|
| 1 | 2LO shared creds for user data | Confused-deputy leak -> 3LO + PKCE |
| 2 | 3LO for nightly batch triage | No human for consent -> 2LO grant |
| 3 | Secret/bearer in LLM prompt | Prompt leak/logs -> Auth Manager |
| 4 | Forward inbound token to tool | Passthrough ban -> RFC 8707 `aud` |
