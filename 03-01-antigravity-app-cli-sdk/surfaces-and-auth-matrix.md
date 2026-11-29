# Antigravity: Surfaces, Sign-In Tiers, Exam Rules & Cleanup (L3.1)

Facts verified against official Google Antigravity and Gemini Enterprise documentation on **2026-11-25**.

---

## 1. The Three Core Surfaces (and IDE Extensions)

| Surface | Package / Version (2026-11-25) | Best Engineering Job | Key Capabilities |
|---|---|---|---|
| **Antigravity App** | Desktop app (`v2.35.2`) · macOS, Windows, Linux tarball (`./Antigravity`) | Interactive multi-file development, visual diff & artifact review, managing parallel threads across multiple repos | Standalone desktop command center evolved from Agent Manager; scheduled tasks, environment/project/branch switching, sync pair-programming + async background agents |
| **Antigravity CLI (`agy`)** | Binary `agy` (`v1.5.16`) · `~/.local/bin/agy` | Terminal-native coding, SSH workflows, CI pipelines, and shell automation | Interactive TUI plus **headless print mode** (`agy -p "..." --output-format json\|stream-json`, `--json-schema`, clean `stdout` vs. `stderr` diagnostics) |
| **Antigravity SDK** | PyPI `google-antigravity` (`v0.1.24`, Python 3.10+) | Programmatic multi-agent orchestration embedded inside Python applications, eval harnesses, or internal tools | Async `Agent(LocalAgentConfig(...))` runtime bundling its own compiled binary; `CapabilitiesConfig(enabled_tools=BuiltinTools.read_only())`, declarative policies, custom Python tools, subagents |
| *Antigravity for IDEs* | Editor extensions (GA: VS Code, Visual Studio, JetBrains, Zed, Xcode, Eclipse; Preview: Android Studio) | Keeping autonomous agent assistance directly inside an existing enterprise IDE | Supported for Gemini Enterprise. **Note:** the standalone Antigravity IDE is **not** supported for enterprise deployments |

---

## 2. Three Sign-In & Billing Options Compared

| Dimension | Personal Google Account | Pay As You Go on a Google Cloud Project | Gemini Enterprise (Corporate License) |
|---|---|---|---|
| **Plans / Editions** | Free, Google AI Plus, Google AI Pro, Google AI Ultra | No Gemini Enterprise seat license; per-token billing on your own Cloud Billing project | Gemini Enterprise Standard, Plus, or **Gemini Enterprise Pay-as-you-go edition** (chosen under *Subscription*) |
| **Legal Terms** | Consumer Antigravity Terms of Service | **Google Cloud Terms of Service** | **Google Cloud Terms of Service** |
| **Telemetry** | User opt-out (`Settings > Account` or CLI `/config`) | **Always off** | Logged to your enterprise project; governed centrally |
| **Required API & IAM** | None (consumer OAuth) | Billing-enabled project + `aiplatform.googleapis.com` + `roles/aiplatform.user` (`aiplatform.endpoints.predict`) | Active non-trial subscription (or invoiced trial) + **`roles/discoveryengine.agentspaceUser`** (Admin role alone cannot use tools) |
| **Enterprise Controls** | None — Google Workspace plans do **not** include Antigravity plans | Project IAM, Cloud Billing auditability, `global`/`us`/`eu` endpoints, ADC for headless CI | SSO or BYOID/WIF (Okta/IdP), VPC Service Controls, centralized sandbox & terminal review policies, JSON MCP server allowlist |
| **Best Fit** | Solo study and personal prototyping | Teams without Gemini Enterprise seats, CI/CD runners, and governed project labs | Regulated organizations requiring centralized admin policy, WIF, and VPC Service Controls |

> **Important distinction:** **Pay As You Go on your own Google Cloud project** requires only `aiplatform.googleapis.com` and `roles/aiplatform.user` (no Gemini Enterprise license). The **Gemini Enterprise Pay-as-you-go edition** is a separate Gemini Enterprise subscription tier selected under *Subscription* and requires `roles/discoveryengine.agentspaceUser`.

---

## 3. Verified Install, Auth & Verification Commands

### Install CLI (`agy`) and Python SDK (`google-antigravity`)
```bash
# Antigravity CLI (Linux / macOS)
curl -fsSL https://antigravity.google/cli/install.sh | bash
agy --version

# Antigravity Python SDK (Python 3.10+, inside ~/kestrel-lab)
uv add google-antigravity
```

### Configure Pay As You Go on Your Google Cloud Project (Headless ADC)
```bash
export PROJECT_ID="$(gcloud config get-value project)"
gcloud services enable aiplatform.googleapis.com --project="$PROJECT_ID"

# Run once interactively (keep credentials file private; never print it)
gcloud auth application-default login --project "$PROJECT_ID"

# Enable ADC for Antigravity CLI (and App launched from shell)
export AGY_ADC_AUTH=true
export GOOGLE_CLOUD_QUOTA_PROJECT="$PROJECT_ID"
export GOOGLE_CLOUD_LOCATION="global"

# Enable Google Cloud Agent Platform routing for the Python SDK
export GOOGLE_GENAI_USE_VERTEXAI=True
export GOOGLE_CLOUD_PROJECT="$PROJECT_ID"
```

*(ADC resolves project ID in order: 1. `quota_project_id` in the ADC JSON file, 2. `GOOGLE_CLOUD_QUOTA_PROJECT` for CLI, 3. metadata server for service accounts. Location defaults to `global` if `GOOGLE_CLOUD_LOCATION` is unset.)*

### Verify Live Runs on Kestrel's Legacy Repo
```bash
# 1. Run existing unit tests first
python3 -m unittest discover -s . -p "test_*.py" -v

# 2. Headless CLI run returning machine-readable JSON on stdout (diagnostics stay on stderr)
agy -p "Summarize tracking_service.py in two sentences and name one legacy risk." \
  --output-format json | jq '{status, duration_seconds, num_turns, usage, response}'

# 3. Programmatic Python SDK verification (read-only built-in tools)
uv run python sdk_check.py --project "$PROJECT_ID" --location global
```

---

## 4. Section 2.1 Exam Decision Rules & Named Traps

| Exam Scenario / Constraint | Right Choice | Named Trap to Eliminate |
|---|---|---|
| Regulated company needs coding agents under Google Cloud Terms of Service with zero consumer telemetry | **GCP Project Pay As You Go** (no GE license) or **Gemini Enterprise** (centralized admin, WIF, VPC-SC) | **Personal Google AI Pro/Ultra plan** or plain Google Workspace account (consumer ToS, no org admin controls; Workspace plans do not include Antigravity) |
| Headless CI/CD pipeline needs JSON output on pull requests without opening a desktop window | **Antigravity CLI** (`agy -p "..." --output-format json`) with ADC | **Antigravity App** (interactive desktop GUI) or **standalone Antigravity IDE** (not supported for enterprise use) |
| Custom Python service needs programmatic tool restriction (`BuiltinTools.read_only()`) and multi-agent loops | **Antigravity SDK** (`google-antigravity`) with `vertex=True` and ADC | Shelling out brittle screen automation against the desktop App |
| Team enables Gemini Enterprise Admin role for engineers so they can launch Antigravity CLI | Grant **`roles/discoveryengine.agentspaceUser`** | Assuming Gemini Enterprise Admin alone grants developer tool access (it does not) |
| Enterprise security team asks if Antigravity `auto` execution mode is enabled for business users | Business/enterprise accounts fall back to **`default`** mode (`auto` is unavailable) | Assuming `auto` mode is available on business or enterprise accounts |

---

## 5. Verified Lab Cost & Cleanup Routine

- **Per-token cost (Agent Platform pricing, checked 2026-11-25):**
  - **Gemini 4 Hydrogen (`global`):** `$1.50` / 1M input tokens, `$7.50` / 1M output tokens (`$1.65` / `$8.25` non-global).
  - **Gemini 3.8 Flash (`global`):** `$0.75` / 1M input, `$3.75` / 1M output introductory through `2026-12-31` (`$1.50` / `$7.50` starting `2027-01-01`).
  - Both live verification calls in this lesson consume only a few thousand tokens (**under `$0.02` total**), and this lesson provisions **zero idle cloud resources**.
- **Clean up after the lab:**
  ```bash
  # Clear ADC override from current shell (and run /logout inside agy if signed in interactively)
  unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_GENAI_USE_VERTEXAI

  # Confirm starter tests still pass and workspace is clean
  python3 -m unittest discover -s . -p "test_*.py" -v

  # Run standard lab cleanup check
  cd ~/kestrel-lab && ./scripts/cleanup.sh --dry-run
  ```
