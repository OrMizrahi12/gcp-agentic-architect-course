# Section 2 Elimination Sheet: Coding Agents (~17% of Exam)

Course : Google Cloud Certified Professional Agentic Architect (Exam Prep)
Module : Module 3 · Lesson 3.13 (Exam Guide Sections 2.1 & 2.2)
Checked: 2026-11-26 against primary Google Cloud, Antigravity & Claude docs

Run the interactive terminal drill locally (no cloud account required):
  python3 section2_drill.py
  python3 section2_drill.py --auto-preview --delay 0.8

============================================================================
1. EXAM GUIDE SECTION 2 QUICK REFERENCE (2.1 & 2.2 · ~17% WEIGHT)
============================================================================

AXIS 1 — WHERE DOES CODE RUN? (SANDBOX CHOICE)
----------------------------------------------------------------------------
Boundary            | Best Fit                   | Key Exam Proof
--------------------|----------------------------|--------------------------
Antigravity Local   | 1 developer laptop ($0)    | Linux namespaces / macOS
(--sandbox)         | Fast local iteration       | Seatbelt / Win AppCont.;
                    |                            | NOT central org control
--------------------|----------------------------|--------------------------
Cloud Workstations  | Interactive VPC developers | Custom golden image,
(managed VM IDE)    | Persistent /home disk,     | startup.d >200, idle
                    | browser/SSH, VPC-SC        | suspend, $0.20/hr idle
--------------------|----------------------------|--------------------------
GKE Sandbox         | Ephemeral, multi-tenant,   | runtimeClassName: gvisor
+ Agent Sandbox     | autonomous untrusted CI    | (or microVM), warm pool,
(gVisor / microVM)  | 100s of concurrent runs    | default-deny NetworkPol
----------------------------------------------------------------------------

AXIS 2 — HOW DO YOU STEER THE AGENT? (CUSTOMIZATION CHOICE)
----------------------------------------------------------------------------
Primitive       | Path / API                | Role & Hard Rule
----------------|---------------------------|-------------------------------
Rule            | AGENTS.md, .agents/rules/ | Always-on / glob / model /
                |                           | manual; cumulative; <=24 KB
                |                           | & 20K budget; PROBABILISTIC
----------------|---------------------------|-------------------------------
Skill           | .agents/skills/<n>/       | Progressive disclosure (name
                | SKILL.md (+scripts/refs)  | + desc first, body on demand)
----------------|---------------------------|-------------------------------
Hook            | .agents/hooks.json        | DETERMINISTIC PreToolUse /
                | (NOT settings.json!)      | PostToolUse: allow/ask/deny
----------------|---------------------------|-------------------------------
MCP Server      | .agents/mcp_config.json   | External tools (stdio or
                | (lazy by default)         | Streamable HTTP, ADC auth)
----------------|---------------------------|-------------------------------
Subagent        | .agents/agents/<n>.md     | Fresh isolated context, own
                | (max nesting depth 10)    | tools, model & exec policy
----------------|---------------------------|-------------------------------
Plugin          | .agents/plugins/<n>/      | Bundles all 5 primitives;
                | plugin.json + agents/     | namespaced <plugin>:<skill>
----------------|---------------------------|-------------------------------
Skill Registry  | aiplatform v1beta1        | Cross-repo mutable skill +
(Preview)       | (us-central1/eu-w4/us-e5) | immutable revisions; 24h
                |                           | cooldown on deleted skillId
----------------|---------------------------|-------------------------------
Agent Registry  | agentregistry v1          | Org catalog + ENABLED_BLOCKING
(skills Preview)| gcloud agent-registry     | security scans & Org Policy
----------------------------------------------------------------------------

CLAUDE CODE ON GOOGLE CLOUD & AGENTS CLI QUICK SPLIT
----------------------------------------------------------------------------
- Google-managed (Agent Platform): CLAUDE_CODE_USE_VERTEX=1,
  roles/aiplatform.user, aiplatform.googleapis.com, Google sole processor
  (VPC-SC, CMEK, FedRAMP High). Pin GA 5.5 on global/us/eu (us-east5 is
  Claude 4.6 & earlier only; unpinned hits Opus 5.5 2x & EOL Sonnet 4.5).
- Anthropic-managed: CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1,
  roles/claude.user, wrkspc_..., claude.googleapis.com, Marketplace CCUs,
  Anthropic is data processor (day-one features, Claude Console).
- Agents CLI (agents-cli): Tool FOR coding agents (NOT a coding agent).
  uvx google-agents-cli setup installs 7 skills. Non-interactive default /
  -y = Agent Mode (CI & coding agents); -i = Human Mode (terminal prompts).
============================================================================

---

## 2. Four Different Things Called "Plugins" or "Extensions"

| Name | Where it lives | What it actually does |
|---|---|---|
| **Antigravity Plugin** | `.agents/plugins/` or `~/.gemini/config/plugins/` (`plugin.json`) | Bundles 5 coding-agent primitives (skills, rules, hooks, MCP servers, `agents/`). Imports legacy Gemini CLI extensions (`agy plugin import gemini`) and Claude Code plugins (`agy plugin import claude`). |
| **Antigravity IDE Extension** | VS Code, JetBrains, Visual Studio, Zed, Xcode, Eclipse | Editor client connecting an existing IDE to Antigravity (distinct from the unsupported standalone Antigravity IDE for enterprise). |
| **ADK Plugin** | Python `BasePlugin` on ADK `Runner` / `App` | Runtime global callbacks across deployed ADK agents (e.g., `ModelArmorPlugin`, `BigQueryAgentAnalyticsPlugin`, `LoggingPlugin`). |
| **Agents CLI Extension** | `agents-cli-extension.yaml` (`agents-cli extension add`) | Experimental `v1alpha1` customization overriding or adding `agents-cli` lifecycle commands (`deploy`, `eval.run`); `--bq-analytics` enables the BigQuery Agent Analytics plugin. |

---

## 3. Five Named Section 2 Exam Traps

1. **Trap 1 — Rules (probabilistic guidance) vs. Hooks (deterministic enforcement) vs. Skills (progressive disclosure).**
   Rules (`AGENTS.md`, `.agents/rules/*.md`) inject cumulative instructions up to 24 KB per file and a 20,000-token budget, but a model can still be prompt-injected or drift. Hard pre-execution blocks require a `PreToolUse` hook in `.agents/hooks.json` (never `settings.json`) returning `deny`. Large multi-step procedures belong in `.agents/skills/<name>/SKILL.md` so only `name` + `description` load until relevant.
2. **Trap 2 — Local laptop sandbox vs. Cloud Workstations vs. GKE Sandbox (Agent Sandbox).**
   Antigravity's terminal sandbox (`agy --sandbox`: Linux namespaces, macOS `sandbox-exec`, Windows AppContainer) is zero-cost local defense-in-depth on one machine, never central enterprise control. Interactive developers who need a private VPC, custom golden image (`/etc/workstation-startup.d/` > 200), persistent `/home` disk, and idle suspension belong on **Cloud Workstations**. Ephemeral, multi-tenant, or autonomous untrusted CI runs need **GKE Sandbox** (`runtimeClassName: gvisor` or microVM) with **Agent Sandbox** `SandboxWarmPool` and default-deny `NetworkPolicy` (plain containers share the host Linux kernel).
3. **Trap 3 — Claude Code offering confusion & unpinned model defaults.**
   **Google-managed Agent Platform** (`CLAUDE_CODE_USE_VERTEX=1`, `roles/aiplatform.user`, `aiplatform.googleapis.com`) keeps Google as sole data processor with VPC Service Controls, CMEK, and FedRAMP High. **Anthropic-managed** (`CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1`, `roles/claude.user`, `ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID`) makes Anthropic the data processor via `claude.googleapis.com` and Marketplace CCUs. Leaving Vertex model variables unpinned defaults to `claude-opus-5-5` (2x Sonnet cost) and deprecated `claude-sonnet-4-5@20250929` (shutdown `2026-11-30`), while single-region endpoints (`us-east5`, `europe-west1`) only serve Claude 4.6 and earlier — pin GA `claude-sonnet-5-5` / `claude-haiku-5-5` on `global`, `us`, or `eu`.
4. **Trap 4 — `Deny > Ask > Allow`, Enterprise `auto` mode block, Admin vs. User IAM, and Skill Registry cooldown.**
   Permission precedence is strictly **`Deny > Ask > Allow`** regardless of JSON order or execution mode. **`auto` mode is unavailable on business and Gemini Enterprise accounts** (falls back to `default`). In Gemini Enterprise, `roles/discoveryengine.agentspaceAdmin` configures policies but cannot use AI developer tools without **`roles/discoveryengine.agentspaceUser`**. In **Skill Registry** (`aiplatform.googleapis.com` `v1beta1`, Preview), create new immutable revisions via `UpdateSkill` (`PATCH`) — deleting a skill locks its `skillId` for **24 hours**.
5. **Trap 5 — Blind coding-agent edits & Agents CLI role/mode confusion.**
   Before merging coding-agent refactors, optimizations, or security patches: lock behavior with **characterization tests**, measure hotspots with **`cProfile`** and verify output parity, write a failing **PoC security regression test**, and manually review every diff hunk in `default` mode (sales-gated Preview **CodeMender** applies the same sandbox + PoC + diff confirmation loop). **Agents CLI** (`agents-cli`) is a lifecycle tool *for* coding agents (installing 7 `google-agents-cli-*` skills via `uvx google-agents-cli setup`), never a coding agent itself; its default non-interactive **agent mode** (`-y` / `--auto-approve`) drives CI and coding agents, whereas `-i` / `--interactive` **human mode** prompts interactively and hangs unattended pipelines.

---

## 4. Five Original Drill Scenarios & Complete Elimination Key

### Q1 (Guide 2.1 / 2.2 · Trap 1) — Customization: Hook vs Skill
**Scenario:** Kestrel Couriers uses Antigravity CLI across its `Dispatch` repos. Security needs a deterministic block stopping `rm -rf` and edits to `billing_policy.json` before tools execute, while a 180-line parcel SLA checklist loads only on demand.
**Deciding constraint:** Hard pre-tool block (zero prompt bypass) + on-demand progressive-disclosure skill.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Put the delete ban in an `always_on` rule + inline SLA checklist | Eliminated | **Trap 1:** Rules are probabilistic guidance (24 KB/file, 20K-token budget), never deterministic pre-tool gates, and inlining 180 lines bloats every turn. |
| **B.** `.agents/hooks.json` `PreToolUse` deny hook + `.agents/skills/` skill | **Verified Answer** | `PreToolUse` intercepts tool calls over stdin/stdout JSON before execution (`deny`), while `.agents/skills/<name>/SKILL.md` loads via progressive disclosure. |
| **C.** Expose the SLA checklist via an eager MCP server + `disabledTools` | Eliminated | MCP bridges external APIs/data; marking tools eager bloats baseline context and does not intercept local shell `rm -rf` or file-write tools. |
| **D.** Delegate edits to a subagent (`commandExecutionPolicy: sandbox`) | Eliminated | Subagents isolate context and tools, yet a sandboxed agent can still write inside the workspace without a deterministic `PreToolUse` deny gate. |

**Official docs (checked 2026-11-26):**
- `https://antigravity.google/docs/hooks/`
- `https://antigravity.google/docs/skills/`
- `https://antigravity.google/docs/rules/`
- `https://antigravity.google/docs/mcp/`

---

### Q2 (Guide 2.1 · Trap 2) — Sandbox: 300 Untrusted CI Runs
**Scenario:** Horizon FinTech runs 300 concurrent CI coding agents that test untrusted external contributor PRs. Jobs require kernel isolation from the host, default-deny egress, sub-second startup, and zero interactive browser IDE.
**Deciding constraint:** 300 ephemeral untrusted CI jobs + kernel isolation + default-deny egress.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Antigravity local sandbox (`agy --sandbox`) on one shared Linux VM | Eliminated | **Trap 2:** Local OS namespaces defend one developer laptop, never central multi-tenant Pod isolation or 300-way CI concurrency. |
| **B.** Cloud Workstations (custom image, home disk, idle suspend) | Eliminated | Cloud Workstations serves interactive VPC developers needing a managed IDE and persistent `/home` disk, not 300 ephemeral CI jobs. |
| **C.** GKE Sandbox (`gVisor`) + Agent Sandbox warm pools & deny policy | **Verified Answer** | `runtimeClassName: gvisor` provides userspace kernel isolation per Pod; `SandboxWarmPool` enables sub-second claims and default-deny `NetworkPolicy` blocks egress/metadata. |
| **D.** Plain GKE containers (`runAsNonRoot`) + an `always_on` safety rule | Eliminated | Plain containers share the host Linux kernel (no gVisor/microVM boundary), and probabilistic rules cannot stop container escapes. |

**Official docs (checked 2026-11-26):**
- `https://docs.cloud.google.com/kubernetes-engine/docs/concepts/machine-learning/agent-sandbox`
- `https://docs.cloud.google.com/workstations/docs/agent-optimized-development`
- `https://antigravity.google/docs/sandbox/`

---

### Q3 (Guide 2.1 · Trap 3) — Claude on GCP: VPC-SC & Pinning
**Scenario:** MedGrid Health connects Claude Code to Google Cloud for regulated clinical apps. Compliance requires Google as sole data processor, VPC Service Controls, CMEK, FedRAMP High, and predictable costs with zero retired models.
**Deciding constraint:** Sole Google data processor (VPC-SC, CMEK, FedRAMP High) + pinned GA Claude 5.5 IDs.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** `CLAUDE_CODE_USE_VERTEX=1` (`roles/aiplatform.user`) pinned to 5.5 on `us` | **Verified Answer** | Google-managed Agent Platform (`aiplatform.googleapis.com`) keeps Google as sole processor (VPC-SC, CMEK, FedRAMP High), and pinned `claude-sonnet-5-5` / `claude-haiku-5-5` run on `global`/`us`/`eu` without retired defaults. |
| **B.** `CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1` (`roles/claude.user`) + `wrkspc` | Eliminated | **Trap 3:** Anthropic-managed runs on Anthropic infra (`claude.googleapis.com`) with Anthropic as data processor, lacking sole-Google VPC-SC / FedRAMP High boundary. |
| **C.** `CLAUDE_CODE_USE_VERTEX=1` with all model env vars left unpinned | Eliminated | Unpinned defaults invoke `claude-opus-5-5` (2x Sonnet cost) and deprecated `claude-sonnet-4-5@20250929` (shutdown `2026-11-30`). |
| **D.** `CLAUDE_CODE_USE_VERTEX=1` pinning `claude-sonnet-5-5` on `us-east5` | Eliminated | Single-region endpoints (`us-east5`, `europe-west1`) serve Claude 4.6 and earlier only; Claude 5+ requires `global`, `us`, or `eu`. |

**Official docs (checked 2026-11-26):**
- `https://code.claude.com/docs/en/google-vertex-ai`
- `https://code.claude.com/docs/en/claude-models-on-google-cloud-anthropic-managed`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/partner-models/claude`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/deprecations/partner-models`

---

### Q4 (Guide 2.1 / 2.2 · Trap 4) — Modes, Deny & Skill Registry
**Scenario:** Kestrel Couriers runs Antigravity CLI under Gemini Enterprise across 15 service repos. Teams need immutable pinned skill revisions plus CLI permission rules allowing `git` while hard-blocking `git push --force` across all enterprise seats.
**Deciding constraint:** Shared immutable revisions + `Deny > Ask > Allow` + Enterprise execution mode rules.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Put `allow command(git)` after `deny` force-push + `--mode=auto` | Eliminated | **Trap 4:** `auto` mode is unavailable on business and Gemini Enterprise accounts (falls back to `default`), and `allow` never overrides `deny` regardless of JSON order. |
| **B.** Copy `.agents/skills/` to 15 repos + grant only `agentspaceAdmin` | Eliminated | Copy-pasting skills drifts without immutable revisions, and `roles/discoveryengine.agentspaceAdmin` cannot use AI developer tools without `roles/discoveryengine.agentspaceUser`. |
| **C.** Delete/recreate Skill Registry `skillId` per release + `--mode=auto` | Eliminated | Deleting a skill reserves its `skillId` for **24 hours** (use `UpdateSkill` for new immutable revisions instead), and `auto` is blocked on Enterprise accounts. |
| **D.** Skill Registry `v1beta1` pinned revisions + `deny`/`allow` in `default` | **Verified Answer** | Skill Registry (`aiplatform.googleapis.com` `v1beta1`) hosts mutable skills with immutable pinned revisions, `Deny > Ask > Allow` blocks force-push unconditionally, and `default` mode works across Enterprise seats. |

**Official docs (checked 2026-11-26):**
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/skill-registry/create-manage`
- `https://antigravity.google/docs/permissions/`
- `https://antigravity.google/docs/cli/modes/`
- `https://docs.cloud.google.com/gemini/enterprise/docs/ai-developer-tools-overview`

---

### Q5 (Guide 2.1 / 2.2 · Trap 5) — Refactor, Patch & Agents CLI
**Scenario:** Kestrel's legacy `Dispatch` service has an `O(N^2)` latency regression and an f-string SQL injection vulnerability. After fixing it with a coding agent, CI must programmatically evaluate and deploy the companion ADK agent using Agents CLI without hanging on interactive prompts.
**Deciding constraint:** Tests + `cProfile` + failing SQLi PoC + diff review AND non-interactive Agents CLI in CI.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Use `Turbo` mode to rewrite directly, then `agents-cli deploy -i` | Eliminated | **Trap 5:** Unrestricted `Turbo` rewrites without characterization tests or profiling risk regressions, and `-i` (`--interactive`) enables human prompts that hang headless CI. |
| **B.** Tests, `cProfile`, SQLi PoC + diff review; `agents-cli` default/`-y` | **Verified Answer** | Characterization tests, `cProfile`/parity benchmarks, failing PoC regression tests, and manual diff review prove safety, while Agents CLI default non-interactive **agent mode** (`-y`) automates CI cleanly. |
| **C.** Replace Antigravity with `agents-cli` as the refactoring agent | Eliminated | Agents CLI is a lifecycle tool *for* coding agents (installing 7 skills via `uvx google-agents-cli setup`), not a coding agent itself. |
| **D.** Add an `always_on` speedup rule and skip diff review via `eval -i` | Eliminated | Rules cannot profile bottlenecks or prove exploit closure; `eval run` grades agent traces (never replacing security diff review), and `-i` blocks CI. |

**Official docs (checked 2026-11-26):**
- `https://google.github.io/agents-cli/cli/`
- `https://google.github.io/agents-cli/reference/skills/`
- `https://antigravity.google/docs/cli/modes/`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/agents/codemender/fix-and-patch`
