# Lesson 5.8 — Build an MCP server and host it on Cloud Run

This folder contains the standalone starter kit for **Lesson 5.8: Build an MCP server and host it on Cloud Run** in the *Google Cloud Certified Professional Agentic Architect* course (**Exam Section 3.2**).

You will build and verify a stateless **Streamable HTTP** custom MCP server (`fastmcp==4.2.6`) for Kestrel Couriers' proprietary internal Claims & Customs API, deploy it privately on **Google Cloud Run** behind IAM and ingress controls, wire a synchronous **Google ADK `2.15.1`** Dispatch agent (`gemini-3.8-flash`) with auto-refreshing **Google OIDC ID tokens**, verify live calls (`403` unauthenticated, `401` OAuth2 access token, `200` OIDC ID token with `session=none`), and tear down every resource back to **`$0.00/hr`** idle cost.

All Cloud Run MCP hosting documentation, `gcloud run deploy` flags, `fastmcp==4.2.6`, `google-adk[mcp]==2.15.1`, and `google-auth==2.63.1` details were verified against official primary sources on **November 26, 2026**.

## Files in this kit

- [`server/server.py`](server/server.py) — Stateless FastMCP `4.2.6` Streamable HTTP MCP server (`stateless_http=True`, `/mcp`, `$PORT`) exposing `get_customs_clearance`, `quote_expedited_reroute`, and `validate_refund_policy` with strict `KC-NNNNN` validation.
- [`server/Dockerfile`](server/Dockerfile) — Hardened container image setting `FASTMCP_STATELESS_HTTP=true`, `PORT=8080`, and a non-root `mcpuser` runtime user.
- [`server/requirements.txt`](server/requirements.txt) — Pinned runtime dependencies (`fastmcp==4.2.6`, `uvicorn==0.54.0`).
- [`deploy_cloud_run_mcp.sh`](deploy_cloud_run_mcp.sh) — Idempotent deploy helper (`--step build|iam|deploy|verify-403|test|cleanup|all`, `--ingress-mode internal|all-iam`, `--dry-run`) defaulting to `--ingress=internal --no-allow-unauthenticated --min-instances=0` with dedicated runtime SA and Secret Manager mounting.
- [`kestrel_mcp_client/__init__.py`](kestrel_mcp_client/__init__.py) — Standard ADK package export (`from .agent import root_agent`).
- [`kestrel_mcp_client/agent.py`](kestrel_mcp_client/agent.py) — Synchronous ADK `2.15.1` `root_agent` (`gemini-3.8-flash`) using `McpToolset(StreamableHTTPConnectionParams(...), header_provider=CloudRunOidcHeaderProvider(...))` with bare-origin `normalize_audience`, `bind_id_token=False` for standard `*.run.app` URLs (`google-auth>=2.62`), 5-minute pre-expiry JWT refresh, and optional `X-Serverless-Authorization`.
- [`verify_mcp_call.py`](verify_mcp_call.py) — Local ASGI + OIDC gate verifier (`--local-test`) and live remote Cloud Run + ADK verifier (`--remote-url "$KESTREL_MCP_SERVICE_URL" --run-adk`).
- [`test_custom_mcp_lab.py`](test_custom_mcp_lab.py) — 7 stdlib unit tests validating Kestrel tool business logic, stateless configuration, OIDC vs access token handling and JWT refresh, synchronous ADK structure & non-root Dockerfile, shell script syntax & dry-runs, `py_compile`, card width (`<= 76` chars), and hygiene checks.
- [`custom-mcp-cloud-run-card.md`](custom-mcp-cloud-run-card.md) — Section `3.2` exam reference card covering Cloud Run hosting/transport rules, ID vs access token comparison, defense-in-depth flags, the four-way Section `3.2` tool boundary (L5.6–L5.9), and four named exam traps.
- [`cleanup.sh`](cleanup.sh) — Mandatory teardown script (`--dry-run` default; pass `--apply` to delete Cloud Run service, Artifact Registry image/repo, Secret Manager secret, runtime service account, and local state back to `$0.00/hr` idle).

## Quick start (offline, `$0.00/hr`)

```bash
# 1. Run all 7 stdlib unit tests (zero cloud resources or external packages needed)
python3 test_custom_mcp_lab.py -v

# 2. Preview production internal-ingress deploy flags safely
./deploy_cloud_run_mcp.sh --step deploy --ingress-mode internal --dry-run

# 3. Run local stateless FastMCP + OIDC gate + ADK McpToolset proof
uv run --with "fastmcp==4.2.6" --with "uvicorn==0.54.0" --with "google-adk[mcp]==2.15.1" \
  python3 verify_mcp_call.py --local-test

# 4. Preview teardown safely
./cleanup.sh --dry-run
```

## Live Cloud Run deploy, verification & cleanup

```bash
export PROJECT_ID="your-gcp-project-id"
export REGION="us-central1"

# 1. Build container image, provision runtime SA + Secret Manager, deploy privately
./deploy_cloud_run_mcp.sh --step build
./deploy_cloud_run_mcp.sh --step iam
# Production VPC perimeter (external internet blocked with HTTP 404 before IAM):
#   ./deploy_cloud_run_mcp.sh --step deploy --ingress-mode internal
# Lab verification outside a VPC (Cloud Run IAM still enforces HTTP 403 unauthenticated):
./deploy_cloud_run_mcp.sh --step deploy --ingress-mode all-iam

# 2. Prove unauthenticated callers receive HTTP 403 Forbidden
./deploy_cloud_run_mcp.sh --step verify-403 --ingress-mode all-iam

# 3. Verify 403 / 401 / 200 + live ADK Dispatch tool calls
source .mcp_deploy.env
uv run --with "google-adk[mcp]==2.15.1" \
  python3 verify_mcp_call.py --remote-url "$KESTREL_MCP_SERVICE_URL" --run-adk

# 4. Tear down EVERY resource back to $0.00/hr idle cost
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & cleanup

- Cloud Run uses `--min-instances=0` (`$0.00/hr` idle compute), while Artifact Registry and Secret Manager can incur small active-storage charges while deployed.
- Always run `./cleanup.sh --apply` when finished to delete the Cloud Run service, Artifact Registry image and repository, Secret Manager secret, and custom runtime service account back to **`$0.00/hr`** idle cost.

## Official documentation (verified 2026-11-26)

- **Host MCP servers on Cloud Run:** https://docs.cloud.google.com/run/docs/host-mcp-servers
- **Deploy a remote MCP server on Cloud Run:** https://docs.cloud.google.com/run/docs/tutorials/deploy-remote-mcp-server
- **Cloud Run authentication & IAM:** https://docs.cloud.google.com/run/docs/securing/authenticating
- **Service-to-service OIDC ID tokens:** https://docs.cloud.google.com/run/docs/authenticating/service-to-service
- **Restricting ingress for Cloud Run:** https://docs.cloud.google.com/run/docs/securing/ingress
- **Authenticate AI agents on Cloud Run (`bind_id_token=False`):** https://docs.cloud.google.com/run/docs/ai/authenticate-agents
- **Session affinity (best effort only):** https://docs.cloud.google.com/run/docs/configuring/session-affinity
- **ADK — MCP tools & deployment:** https://adk.dev/tools-custom/mcp-tools/deployment/
- **MCP Transports specification (2026-07-28):** https://modelcontextprotocol.io/specification/2026-07-28/basic/transports
- **Choose your agentic AI architecture components:** https://docs.cloud.google.com/architecture/choose-agentic-ai-architecture-components
