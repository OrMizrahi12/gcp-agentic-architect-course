# Antigravity Rules vs. Hooks vs. Skills — Section 2.2 Exam-Facts Card

Verified against official Google Antigravity documentation on **2026-11-25** (`antigravity.google/docs/rules/`, `docs/hooks/`, `docs/customization-discovery/`, `docs/at-mentions/`, `docs/permissions/`, `docs/sdk/lifecycle/`).

---

## 1. Antigravity Rules: Paths, 4 Activation Modes & Limits

Rules are **persistent instructions** discovered from disk and injected into the agent's context. Rules are **cumulative** (every discovered rule combines; they never override one another) and reread before every turn without restarting.

### Verified Storage Locations (as of 2026-11-25)

| Scope | Standalone Always-Active Files (No Frontmatter) | Modular Rule Files (YAML Frontmatter Required) |
|---|---|---|
| **Workspace / Directory** *(walks workspace + parents up to `.git` root; never scans subfolders below workspace)* | `<dir>/AGENTS.md`, `<dir>/GEMINI.md`, `<dir>/.agents/AGENTS.md`, `<dir>/.agents/GEMINI.md` | `<dir>/.agents/rules/*.md` *(legacy `<dir>/.agent/rules/*.md`)* |
| **Global** *(all projects)* | `~/.gemini/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.gemini/config/AGENTS.md`, `~/.gemini/config/GEMINI.md` | `~/.gemini/config/rules/*.md` |
| **Plugin-bundled** | — | `~/.gemini/config/plugins/<plugin>/rules/` or `.agents/plugins/<plugin>/rules/` |

### All Four Activation Modes (`.agents/rules/*.md`)

| `trigger` Value | Required Extra Key | How It Activates | Best Use Case |
|---|---|---|---|
| `always_on` | `description` *(recommended fallback)* | Full content injected into the system prompt on **every turn** | Short, universal repository invariants (or place directly in `AGENTS.md`) |
| `glob` | `globs` *(or `glob`)* | Auto-loads when the agent interacts with files matching comma-separated patterns (quote patterns starting with `*`, e.g. `"*.py, *_test.py"`) | Language-, framework-, or folder-specific coding standards |
| `model_decision` | `description` *(required)* | Progressive disclosure: only file path + `description` load upfront; agent reads the full rule when the task matches | Domain-specific guidance (database migrations, refund/exception logic) |
| `manual` | `description` *(recommended)* | Never auto-loaded; attached only when explicitly `@`-mentioned *(supported in Antigravity App & IDE; **not supported in Antigravity CLI**)* | Release checklists and audit rubrics |

**Critical rule limits & failure modes:**
- **Silent discard:** Omitting frontmatter or misspelling `trigger` (such as camelCase `alwaysOn` or `modelDecision`) causes Antigravity to **silently discard** the rule.
- **Flat 1-level scan:** Nested subdirectories under `.agents/rules/` are ignored unless explicitly registered in `.agents/rules.json` (`inherits`, `entries`, `include_only`, `exclude`).
- **Size & token limits:** **24 KB (24,000 bytes)** per-file truncation limit (after `@[label](path)` inlining) and a **20,000-token aggregate rules budget** shared by all active global and `always_on` rules (if exceeded, the largest files are demoted to lightweight `- <path>: <description>` pointers).

---

## 2. Antigravity Hooks: Config, Lifecycle Events & JSON Contract

Hooks execute custom scripts or shell commands at fixed points in Antigravity's execution loop, providing **deterministic runtime enforcement** outside the language model.

### Verified Config Paths & Inspection

- **Workspace:** `.agents/hooks.json`
- **Global:** `~/.gemini/config/hooks.json` *(Hooks placed in `~/.gemini/antigravity-cli/settings.json` are **NOT** loaded.)*
- **Plugin:** packaged inside an installed plugin's `hooks.json`
- **Inspect active hooks:** `/hooks` in Antigravity CLI TUI; `... > Customizations > Hooks` in IDE; `Customizations > Installed` in App.
- **Python SDK (`google-antigravity`):** programmatic lifecycle hook decorators (`@hooks.pre_turn`, `@hooks.on_tool_error`) on `LocalAgentConfig(hooks=[...])`.

### All Six Supported Hook Events

| Event | When It Fires | Regex `matcher`? | Key Output Fields (stdout JSON) |
|---|---|---|---|
| `SessionStart` | Once when a session begins, before first model call | Ignored | `injectSteps` |
| `PreToolUse` | **Before** a tool executes | **Yes** (tool name regex, e.g. `"run_command\|write_to_file"`) | `decision` *(required)*, `reason`, `overwrite`, `permissionOverrides` |
| `PostToolUse` | After a tool completes | **Yes** (tool name regex) | `{}` |
| `PreInvocation` | Before each model call | Ignored | `injectSteps` (`systemMessage`, `userMessage`, `errorMessage`), `terminationBehavior` (`"terminate"`) |
| `PostInvocation` | Immediately after each model call | Ignored | `injectSteps`, `terminationBehavior` (`"force_continue"` \| `"terminate"`) |
| `Stop` | When the execution loop terminates | Ignored | `decision` (`"continue"` re-enters loop), `reason` |

### `PreToolUse` JSON Stdin / Stdout Protocol (camelCase, Exit Code `0`, Default Timeout `30 s`)

- **Stdin JSON:** `toolCall` (`name`, `args`), `stepIdx`, plus common metadata (`conversationId`, `workspacePaths`, `transcriptPath`, `artifactDirectoryPath`, `modelName`, `lastUserInput`).
- **Stdout JSON `decision` values:**
  - `"allow"` — lets the call proceed, delegating to the next hook or default policy.
  - `"auto_approve"` — auto-approves when default policy would prompt (still honors explicit user rules).
  - `"ask"` — prompts the user for approval (respects "Always Allow" settings).
  - `"force_ask"` — always prompts for approval, ignoring cached permissions.
  - `"deny"` — **hard blocks execution immediately**.
  - `"deny_unless_prior_grant"` — denies unless previously approved in a prior grant.
- **Timeout & failure hygiene:** Each handler defaults to `"timeout": 30` seconds (`"type": "command"`). Write guard scripts to **fail closed** (return `{"decision": "deny", ...}` on malformed JSON) and return exit code `0` with valid JSON on stdout.

---

## 3. Rules vs. Hooks vs. Skills (Exam Comparison Matrix)

| Dimension | Rules (`.agents/rules/*.md`, `AGENTS.md`) | Hooks (`.agents/hooks.json`) | Skills (`.agents/skills/<name>/SKILL.md`) |
|---|---|---|---|
| **Mechanism** | Text injected into model context | External command/script run by the runtime | Progressive-disclosure directory bundle (`SKILL.md`, `references/`, `scripts/`) |
| **Enforcement** | **Probabilistic** (guides model tokens; model can still err or drift) | **Deterministic** (code intercepts and blocks or asks before tool runs) | **Procedural** (model follows steps + invokes helper scripts) |
| **Activation** | `always_on`, `glob`, `model_decision`, `manual` | Lifecycle events (`PreToolUse`, `PostToolUse`, `SessionStart`, `PreInvocation`, `PostInvocation`, `Stop`) | Autonomous match on `description` or explicit `/<skill-name>` |
| **Conflicts / Scope** | **Cumulative** (all matching rules combine) | Named hook definitions; explicit Deny > Ask > Allow gate | **Override by precedence** (Repo personal > Workspace > Global > Built-in) |
| **Best Exam Fit** | Coding standards, invariants, domain conventions | Hard security blocks, compliance gates, pre-flight checks, auto-formatters | Reusable multi-step workflows (audits, migrations, reviews) |

---

## 4. Named Section 2.2 Exam Traps

1. **Hard security or compliance block in an `always_on` rule (WRONG):** A rule only asks the language model to behave; prompt injection or reasoning drift can bypass it. When a scenario requires **guaranteed** blocking of destructive commands or protected files before execution, choose a **`PreToolUse` hook** returning `"decision": "deny"` (layered with Antigravity permissions/sandbox).
2. **500-line workflow stuffed into an `always_on` rule (WRONG):** Bloats every turn against the 20,000-token rules budget (and truncates single files past 24 KB). Move multi-step workflows into an on-demand **skill** (`SKILL.md`) and scope file- or domain-specific standards to **`glob`** or **`model_decision`** rules.
3. **Silent rule discard & wrong hook config path:** CamelCase triggers (`alwaysOn`, `modelDecision`) or missing YAML frontmatter in `.agents/rules/*.md` silently drop the rule; putting hooks in `~/.gemini/antigravity-cli/settings.json` instead of `.agents/hooks.json` or `~/.gemini/config/hooks.json` means they never load.
4. **Manual rule `@`-mentions in CLI:** `trigger: manual` rules attach via `@` in Antigravity App and IDE, **not** in Antigravity CLI.

---

## 5. Lab Cost & Cleanup Steps

- **Local files & synthetic hook tests:** **$0**.
- **Live `agy -p` verification (2 short runs on Gemini 4 Hydrogen `global`):** well under **$0.01**, zero idle cloud infrastructure.
- **Cleanup commands:**
  ```bash
  unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_CLOUD_LOCATION
  cd ~/kestrel-lab/kestrel-legacy && python3 -m unittest -v
  cat fixtures/billing_policy.json
  cd ~/kestrel-lab && ./scripts/cleanup.sh --dry-run
  ```
