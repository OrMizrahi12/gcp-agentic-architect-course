# Exam Card: L5.8 Custom MCP Servers on Cloud Run (Section 3.2)

## 1. Hosting & Transport Rules (Verified 2026-11-26)
- Cloud Run hosts remote MCP over **Streamable HTTP** (`/mcp`) or legacy
  SSE; Cloud Run does **NOT** host `stdio` MCP servers.
- **Cloud Run Services only** — Cloud Run Jobs cannot serve MCP endpoints.
- **Agent Runtime does NOT host custom MCP servers** — deploy custom MCP
  containers on **Cloud Run** (serverless, scales to zero) or **GKE**.
- Always enable **`stateless_http=True`** (FastMCP 4.x `http_app` /
  `run_http_async` or `FASTMCP_STATELESS_HTTP=true`): Cloud Run scales
  horizontally across replicas, so in-memory `Mcp-Session-Id` state fails
  when request #2 lands on replica #2. (`--session-affinity` is best-
  effort only and breaks on scale-up, CPU saturation, or restart.)

## 2. OIDC ID Token vs OAuth2 Access Token (Critical Exam Contrast)
| Target Endpoint            | Credential            | Audience / Header   |
|----------------------------|-----------------------|---------------------|
| Private Cloud Run MCP 5.8  | **Google OIDC ID**    | `aud = base URL`    |
| Managed GCP MCP (L5.6)     | **OAuth2 access**     | `x-goog-user-proj.` |
| Cloud Run + User Auth hdr  | ID token custom hdr   | `X-Serverless-Auth` |
| Agent Identity mTLS (Run)  | Cert-bound ID token   | `*.mtls.run.app`    |

- Sending an OAuth2 access token (`gcloud auth print-access-token`) to
  Cloud Run IAM fails **HTTP 401**: Cloud Run requires an OIDC ID token.
- Never hardcode a static token in `StreamableHTTPConnectionParams`:
  ID tokens expire after ~1 hour. Use ADK `header_provider` with
  `google.oauth2.id_token.fetch_id_token(Request(), audience)` (pass
  `bind_id_token=False` for unbound `*.run.app` on `google-auth>=2.62`).

## 3. Defense-in-Depth on Cloud Run
| Layer       | Flag / Role                       | Result / Rule          |
|-------------|-----------------------------------|------------------------|
| Perimeter   | `--ingress=internal`              | **HTTP 404** pre-IAM   |
| IAM AuthZ   | `--no-allow-unauthenticated`      | **HTTP 403** unauth    |
| Invoker     | `roles/run.invoker`               | Least-priv caller SA   |
| Token / Aud | OIDC JWT (`aud = origin`, no /mcp)| **HTTP 401** bad token |
| Secrets     | `--service-account` `--set-secrets`| Zero keys in Git/env  |
| Local Proxy | `gcloud run services proxy SVC`   | Needs reachable URL    |
| Dev OAuth   | `--iap` + `iap.httpsResourceAcc.` | Custom OAuth Client ID |
| Auto-Index  | `--functional-type=mcp-server`    | Registers in Registry  |

## 4. Section 3.2 Four-Way Tool Boundary
| Need                                        | Choose             | Ref  |
|---------------------------------------------|--------------------|------|
| Standard GCP APIs (BQ, Cloud SQL, Firestore)| Managed GCP MCP    | L5.6 |
| Curated prepared SQL + shared DB pool       | MCP Toolbox on Run | L5.7 |
| Proprietary internal API / custom logic     | Custom MCP on Run  | L5.8 |
| 100+ SaaS connectors or enterprise API mgmt | Connectors/Apigee  | L5.9 |

## 5. Four Named Section 3.2 Exam Traps
1. **Access token instead of ID token:** `print-access-token` works for
   BigQuery MCP (L5.6) but fails **HTTP 401** against Cloud Run IAM.
2. **Stateful SSE / missing `stateless_http=True`:** In-memory session IDs
   break across autoscaling Cloud Run replicas (`--session-affinity` is
   best-effort, not durable).
3. **Proxy + `--ingress=internal` myth:** `gcloud run services proxy`
   cannot bypass `--ingress=internal` from outside the VPC.
4. **Wrong hosting runtime or transport:** Agent Runtime does not host
   custom MCP servers, Cloud Run rejects `stdio`, and leaving
   `--allow-unauthenticated` exposes internal company APIs publicly.
