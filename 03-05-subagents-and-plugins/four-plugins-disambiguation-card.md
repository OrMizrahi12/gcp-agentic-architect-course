# Lesson 3.5 Exam-Facts Card: Subagents, Plugins & the Four "Plugins / Extensions"

Verified against official Google Cloud, Antigravity, ADK, and Agents CLI documentation on **2026-11-25**.

---

## 1. Custom Subagents in Antigravity (`antigravity.google/docs/subagents/`)

- **Discovery paths** (flat 1-level scan; deeper folders need `.agents/agents.json`):
  - Workspace: `.agents/agents/<name>.md` or `.agents/agents/<name>/agent.md`
  - Global: `~/.gemini/config/agents/<name>.md` or `~/.gemini/config/agents/<name>/agent.md`
  - Bundled in a plugin: `<plugin-root>/agents/<name>.md` *(NOT `subagents/`)*
- **YAML frontmatter keys:**
  - `name` (required), `description` (required — tells parent planner when to delegate)
  - `tools` (allowlist of built-in tools; omit write/shell tools for read-only; `send_message` always included; **known issue:** misspelled/unmapped tool names can hang execution)
  - `subagent` (`true` allows `invoke_subagent`), `mainAgent` (`true` allows primary session selection via `/agents` or `agy --agent <name>`)
  - `model` (`inherit`, `flash_lite`, `flash`, `pro`)
  - `commandExecutionPolicy` (`off`, `auto`, `eager`, `sandbox`; default `sandbox`)
  - `inheritMcp` / `inheritCustomizations` (default `true`), `skills`, `mcpServers`
- **Isolation vs. inheritance:**
  - **Clean context window:** subagents do NOT inherit the parent's conversation history.
  - **Workspace modes:** `inherit` (same workspace), `branch` (isolated Git worktree, auto-cleaned on kill), `share` (shared directory storage).
  - **Lifecycle states:** `Running` (cancel with `k` in `/agents`), `Idle` (retains context, auto-wakes on message), `Killed` (permanent; JSONL transcripts kept).
  - **Security boundaries:** inherits parent command allowlists, file scopes, and sandbox settings; approvals bubble up (`Alt+J` jump, `Ctrl+K` fast-path confirm); **max nesting depth: 10**.

---

## 2. Antigravity Plugins (`antigravity.google/docs/plugins/` & `/docs/build-plugins/`)

- **Manifest:** `plugin.json` at `<plugin-root>/plugin.json` (or `.antigravity-plugin/plugin.json` in multi-tool repos, which takes precedence). Schema: `https://antigravity.google/schemas/v1/plugin.json`.
- **Five bundled primitives in one versioned unit:**
  1. `skills/<name>/SKILL.md` — namespaced `<plugin>:<skill>` to prevent collisions (invocable via `/<skill-name>`)
  2. `rules/AGENTS.md` and `rules/<name>.md` — cumulative always-on / `glob` / `model_decision` / `manual` rules
  3. `hooks.json` — lifecycle hooks (`cwd` is `<plugin-root>`; use relative paths `./scripts/...`, NOT `${PLUGIN_ROOT}`)
  4. `mcp_config.json` — MCP servers namespaced `<plugin>_<server>`; expands `${PLUGIN_ROOT}`, `${PLUGIN_DATA}`, `${VARIABLE_NAME}`
  5. `agents/<name>.md` — custom agents and subagents
- **Locations & CLI pipeline:**
  - Workspace `.agents/plugins/<name>/` · Global `~/.gemini/config/plugins/<name>/`
  - `agy plugin validate --strict ./kestrel-toolkit` · `agy plugin install ./kestrel-toolkit` · `agy plugin list --json`
  - `agy plugin enable|disable|uninstall <name>` · Marketplace: `@antigravity-plugins-official` & `@antigravity-plugins-partners`
  - **Extension conversion:** `agy plugin import gemini` (converts `~/.gemini/extensions/`, `gemini-extension.json`, `commands/*.toml` → skills, `mcpServers` → `mcp_config.json`) and `agy plugin import claude` (converts `~/.claude/plugins/`, `.claude-plugin/plugin.json`).

---

## 3. The Four Different Things Called "Plugins" or "Extensions"

| Term | Product & Format | What It Actually Does | Exam Scenario Signal |
|---|---|---|---|
| **1. Antigravity Plugin** | Antigravity (`plugin.json` in `.agents/plugins/` or `~/.gemini/config/plugins/`) | Bundles Skills, Rules, Hooks, MCP servers, and Subagents into one versioned package for coding agents | Share team coding-agent customizations via Git, local folder, or Marketplace (`agy plugin`) |
| **2. IDE Extension** | Antigravity for IDEs (VS Code Marketplace, JetBrains, Visual Studio, Zed, Xcode, Eclipse, `agy acp`) | Embeds Antigravity's chat panel, inline diffs, and plans inside your existing code editor | Developers stay in VS Code or JetBrains instead of switching to a standalone IDE |
| **3. ADK Plugin** | Agent Development Kit (`BasePlugin` subclass on `Runner` or `App`) | Runs global lifecycle callbacks across every agent, model, and tool inside a **deployed** custom agent app (e.g., `ModelArmorPlugin`, `BigQueryAgentAnalyticsPlugin`, `ReflectAndRetryToolPlugin`) | Apply logging, Model Armor screening, or retry logic globally to a deployed ADK agent |
| **4. CLI / Tool Extension** | **Agents CLI** (`agents-cli-extension.yaml`, `v1alpha1`) OR legacy **Gemini CLI** (`gemini-extension.json`) / **Claude Code** (`.claude-plugin/plugin.json`) | Agents CLI extensions override/add `agents-cli` commands (e.g., pre-deploy policy checks); Gemini CLI extensions & Claude Code plugins convert into native Antigravity plugins via `agy plugin import` | Override `agents-cli deploy` with org checks (`agents-cli extension add`) OR migrate legacy extensions (`agy plugin import gemini`/`claude`) |

---

## 4. Named Section 2.2 Exam Traps

1. **Four-way "plugin / extension" trap:** Never pick an **ADK `BasePlugin`** (deployed runtime code) when asked to share coding-agent rules/skills/hooks across developers — pick an **Antigravity plugin**. Never pick an **Antigravity plugin** when asked to intercept `agents-cli deploy` commands — pick an **Agents CLI extension** (`agents-cli-extension.yaml`). Never confuse **IDE extensions** (editor UI client) with customization bundles.
2. **Subagent isolation vs. always-on rules:** Always-on rules (`AGENTS.md`) inject instructions into the *same* write-enabled context window; a custom **subagent** runs in a **fresh isolated context window** with its own `tools` allowlist and `model` tier — yet it still **inherits** parent sandbox and permission scopes (cannot bypass parent deny rules) and caps nesting at **10 levels**.
3. **Directory, tool-name, and path traps:** Bundled subagents live in `agents/`, NOT `subagents/`; misspelled tool names in `tools:` can hang a subagent; plugin `hooks.json` runs with `cwd = <plugin-root>` (use `./scripts/...`, NOT `${PLUGIN_ROOT}`), whereas `mcp_config.json` expands `${PLUGIN_ROOT}` and `${PLUGIN_DATA}`.
4. **Conversion trap:** Legacy Gemini CLI extensions (`~/.gemini/extensions/`, `commands/*.toml`) and Claude Code plugins (`~/.claude/plugins/`) do not require manual rewrites — convert them with `agy plugin import gemini` or `agy plugin import claude`.

---

## 5. Cost & Cleanup

- Local subagent files, `agy plugin validate`, `agy plugin install`, `agy plugin import gemini`, and unit tests cost **$0**.
- One optional live `agy -p` subagent delegation check on Gemini 4 Hydrogen (`global`) costs under **$0.01**, with zero idle cloud resources.
- Cleanup: `agy plugin uninstall kestrel-legacy-ext`, `agy plugin uninstall kestrel-toolkit` (or keep workspace copy), remove `~/.gemini/extensions/kestrel-legacy-ext`, `unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_CLOUD_LOCATION`, verify 5/5 tests pass and `cleanup.sh --dry-run` reports zero idle paid resources.
