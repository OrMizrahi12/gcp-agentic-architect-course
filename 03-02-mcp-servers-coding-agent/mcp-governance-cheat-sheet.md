# Antigravity MCP Servers & Governance Cheat Sheet (Lesson 3.2)

Verified against official Google Antigravity, Gemini Enterprise, and Google Cloud MCP
documentation on **2026-11-25** (`antigravity.google/docs/mcp/`,
`docs.cloud.google.com/mcp/overview`, `docs.cloud.google.com/mcp/supported-products`,
`docs.cloud.google.com/mcp/control-mcp-use-iam`,
`docs.cloud.google.com/gemini/enterprise/docs/ai-developer-tools-settings`).

---

## 1. Config File Scopes (Workspace vs. Global vs. Plugin)

| Scope | Exact File Path | Who Sees It | Best Use |
|---|---|---|---|
| **Workspace** | `<workspace>/.agents/mcp_config.json` (also walks up to repo root; legacy `.agent/`, `_agents/`, `_agent/` read) | Everyone cloning the repository | Project-specific local stdio servers, repo-scoped filtered Google Cloud MCP servers |
| **Global (Personal)** | `~/.gemini/config/mcp_config.json` | Every project on your machine (App, CLI, IDE) | Personal cross-repo utilities you want everywhere |
| **Plugin** | `<plugin-root>/mcp_config.json` | Active while the plugin is enabled | Packaged team integrations (e.g. `agy plugin install google-developer-knowledge`) |

- **Interactive inspection:** run `/mcp` inside Antigravity CLI, or open **Customizations → Installed → MCP Servers** in the Antigravity App (or **MCP Store** in IDE).
- **MCP tool permissions:** unconfigured MCP tools default to **Ask** mode; allow or deny rules in `~/.gemini/antigravity-cli/settings.json` use `mcp(server/tool)`, `mcp(server/*)`, or `mcp(*)`.

---

## 2. Transports & JSON Schema (`mcp_config.json`)

| Transport | Required Field | Optional Fields | Rules & Limits |
|---|---|---|---|
| **Local stdio** | `"command"` | `"args"`, `"env"`, `"cwd"` | Subprocess over newline-delimited JSON-RPC 2.0 on stdin/stdout; log diagnostics strictly to stderr |
| **Remote Streamable HTTP** | `"serverUrl"` (alias `"url"`) | `"headers"`, `"authProviderType"`, `"oauth"` | **Streamable HTTP only.** Legacy HTTP+SSE and `"httpUrl"` are **not supported** in Antigravity |
| **Shared controls** | — | `"enabledTools"`, `"disabledTools"`, `"tools"`, `"disabled"`, `"timeoutSeconds"` | Defaults: `180` s per tool call, `300` s to connect (`-1` disables both) |

---

## 3. Google Cloud Managed MCP Servers & Authentication

- **Auth without static keys:** set `"authProviderType": "google_credentials"` in `mcp_config.json`. Antigravity attaches and auto-refreshes **Application Default Credentials (ADC)**:
  ```bash
  gcloud auth application-default login
  gcloud auth application-default set-quota-project "$PROJECT_ID"
  gcloud services enable bigquery.googleapis.com --project="$PROJECT_ID"
  ```
- **Two mandatory IAM layers for Google Cloud MCP servers:**
  1. **`roles/mcp.toolUser`** (`mcp.tools.call`) on the Google Cloud project.
  2. **Underlying product IAM roles** on the target resource (for BigQuery MCP: `roles/bigquery.jobUser` + `roles/bigquery.dataViewer`). Missing either layer fails tool execution.
- **Google Cloud vs. Google (non-Cloud) MCP servers:** Google Cloud MCP servers (`https://bigquery.googleapis.com/mcp`, `https://logging.googleapis.com/mcp`, `https://storage.googleapis.com/storage/mcp`, `https://run.googleapis.com/mcp`, `https://firestore.googleapis.com/mcp`) require `roles/mcp.toolUser` and support IAM allow/deny policies (including `tool.isReadOnly`, `tool.name`, `resource.service`, and `request.auth.oauth.client_id`), Model Armor, and Cloud Audit Logs. Non-Cloud Google MCP servers (such as Developer Knowledge API at `https://developerknowledge.googleapis.com/mcp`) do **not** use `roles/mcp.toolUser` or Cloud IAM policies.
- **Server-side toolsets:** large servers (e.g. Gemini Enterprise Agent Platform `https://aiplatform.googleapis.com/mcp/models`, Knowledge Catalog) publish smaller **toolset endpoints** that behave like virtual MCP servers to curb tool bloat before the client even connects.

---

## 4. Tool Filtering, Lazy Loading & Eager Loading

| Mechanism | Field / Path | What It Does |
|---|---|---|
| **Allowlist filter** | `"enabledTools": [...]` | Exposes **only** listed tools; all other tools on the server are hidden |
| **Denylist filter** | `"disabledTools": [...]` | Hides specific dangerous or noisy tools (e.g. `"purge_test_ledger"`) |
| **Lazy loading (default)** | Cached at `~/.gemini/antigravity-cli/mcp/<server>/<tool>.json` (`~/.gemini/antigravity/mcp/...` in App/IDE) | Keeps full JSON schemas out of the prompt; model lists names, reads schema on demand, and invokes via `call_mcp_tool` |
| **Selective eager loading** | `"tools": {"<tool>": {"eager": true}}` | Registers full schema upfront as `mcp_<server>_<tool>` for single-turn calls at higher per-turn token cost |

- **Evaluation order:** `enabledTools` / `disabledTools` run **first**. A tool marked `"eager": true` that is excluded by `enabledTools` or listed in `disabledTools` stays hidden.

---

## 5. Central Enterprise Governance: Gemini Enterprise Admin Allowlist

In **Google Cloud console → Gemini Enterprise → Settings → AI developer tools → Manage Model Context Protocol (MCP)**:
- **Default state:** MCP servers are **Disabled** until an admin enables them.
- **Admin allowlist JSON (`Allowed server configuration`):**
  ```json
  {
    "mcpServers": {
      "local_servers": [
        { "id": "kestrel-tracker", "command": "python3", "args": ["./kestrel_local_mcp.py"] }
      ],
      "remote_servers": [
        { "id": "bigquery" },
        { "id": "custom-remote-server", "url": "https://mcp.example.com/mcp" }
      ]
    }
  }
  ```
- **Enforcement:** specifying `command` / `args` on `local_servers` **overrides** a developer's local config; unapproved remote servers are blocked. Pair with **IAM deny policies** on `mcp.googleapis.com/tools.call` (for example denying `api.getAttribute('mcp.googleapis.com/tool.isReadOnly', false) == false` to block `execute_sql` server-side).
- **ACP IDE caveat:** in IDEs using the Agent Client Protocol (JetBrains, Android Studio), admin MCP controls operate on a best-effort basis because the IDE can inject its own MCP tools.

---

## 6. Section 2.1 Exam Decision Rules & Named Traps

| Exam Constraint | Right Choice | Named Trap to Eliminate |
|---|---|---|
| Prevent developers from attaching unapproved MCP servers org-wide | **Gemini Enterprise Admin Allowlist** (+ server-side IAM deny policies on `mcp.tools.call`) | Relying only on workspace `enabledTools` / `disabledTools` — developers can edit local `mcp_config.json` |
| Connect 50+ MCP tools without blowing context tokens or tool accuracy | Combine **server toolsets** + **`enabledTools` filtering** + default **lazy tool loading** | Marking every tool `"eager": true` (sends all JSON schemas on every turn) |
| Connect Antigravity to a remote Google Cloud MCP server with zero static keys | `"serverUrl"` (Streamable HTTP) + `"authProviderType": "google_credentials"` + `roles/mcp.toolUser` + product role | Using legacy `"httpUrl"` / HTTP+SSE (unsupported in Antigravity) or hardcoding static API keys / bearer tokens |
| Block BigQuery writes through MCP even if a client forgets `enabledTools` | IAM deny policy on `mcp.googleapis.com/tools.call` where `tool.isReadOnly == false` (blocks `execute_sql`) | Assuming `tools/list` hides denied tools (IAM deny blocks `tools/call`; `tools/list` still returns the list) |

---

## 7. Lab Cost & Clean-Up

- **Cost:** local `kestrel_local_mcp.py` costs **$0.00**; BigQuery `list_dataset_ids` metadata calls cost **$0.00**; a single headless `agy -p` check bills well under **$0.01** in Gemini 4 Hydrogen tokens (`$1.50` / 1M input, `$7.50` / 1M output on `global`). Zero idle resources created.
- **Clean-up:**
  ```bash
  rm -f .agents/mcp_config.json
  unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_CLOUD_LOCATION
  python3 -B -m unittest -v
  ./cleanup.sh --dry-run
  ```
