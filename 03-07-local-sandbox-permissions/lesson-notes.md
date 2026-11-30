# Lesson 3.7 Notes — Sandbox on Your Machine: Permissions and Execution Modes

**Exam Guide Mapping:** Section `2.1` (*Using coding agents in secure sandboxes: GKE, Cloud Workstations, Antigravity*; *Configuring coding agents with MCP servers, custom skills and tool access*).
**Docs snapshot:** Verified `2026-11-25`.

## 1. Core Architecture Idea

A coding agent inspecting an untrusted or legacy repository can encounter hidden prompt injections inside test fixtures, comments, or dependency files. Local containment stacks three guardrails on a single developer machine:

1. **OS-level Terminal Sandbox** — isolates shell commands using native OS primitives (zero VMs or container images to manage, zero startup delay):
   - **Linux:** Kernel namespaces (isolates filesystem, hides host processes, cuts off networking).
   - **macOS:** `sandbox-exec` (Seatbelt SBPL profiles).
   - **Windows:** Process security environments (`AppContainer`, Windows 11 24H2+ with the August 2026 update+).
   - **Default boundary:** Read/write workspace, temp folders, and build caches; read-only `/usr` and `/etc`; `~/.ssh` and `.env` blocked; **no outbound network** unless domains are explicitly allowed via `read_url(...)`.
   - **Container / restricted-host fallback (`v1.4.4+`):** When unprivileged user namespaces or OS sandboxing are unavailable, `enableTerminalSandbox` and `--sandbox` become no-ops, `proceed-in-sandbox` falls back to `request-review`, `auto` mode is hidden, and saved settings stay intact.
2. **Unified Permission Rule Engine (`Deny > Ask > Allow`)** — declared in `~/.gemini/antigravity-cli/settings.json` (`0600`) using `action(target)` rules across `command`, `read_file`, `write_file`, `read_url`, `execute_url`, `download_url` (App), `mcp`, and business/enterprise `unsandboxed`.
   - **Strict precedence:** **`Deny > Ask > Allow`** always — independent of JSON order, rule specificity, or active execution mode (even `--dangerously-skip-permissions` honors explicit `deny` rules).
   - **Implicit file rules:** Allowing `write_file(path)` grants `read_file(path)`; **denying `read_file(path)` immediately blocks `write_file(path)`**.
   - **Shell exact-match guardrail:** Command substitution (`$(...)`, backticks), process substitution (`<(...)`), arithmetic expansion (`$((...))`), brace expansion (`{a,b}`), `git -c core.pager=...`, and `tar --to-command` disable prefix matching and drop back to `Ask` unless matched verbatim.
3. **Execution Modes (`--mode`, `agentMode`, `Shift+Tab`)** — control session autonomy beneath explicit rules:
   - `default` (`""`): inline diff review and command approval prompts.
   - `accept-edits`: auto-approves workspace edits (including subagents) while gating shell commands.
   - `auto`: auto-approves edits, runs commands inside the sandbox, and auto-evaluates safe reversible commands outside it — **requires the terminal sandbox and a personal account (NOT available for business or enterprise accounts, including Gemini Enterprise)**.
   - `plan` (`/plan`): read-only exploration and planning before modifying disk.
   - **Headless CI (`agy -p`):** No TTY exists, so unapproved `Ask` actions are **soft-denied** (exits `0`, prints notice to `stderr`). Pin `--mode`, `--sandbox`, and scoped `permissions.allow` / `permissions.deny` rules rather than reaching for `--dangerously-skip-permissions`.

## 2. Worked Architectural Decision

When configuring Kestrel Couriers' legacy repo (`settings.sandbox.json`), pair:
- **Narrow `allow` rules** for repeatable local work (`command(git)`, `command(regex:python3 -m (unittest|pytest))`, `read_file(src/)`, `write_file(src/)`, `read_url(docs.cloud.google.com)`, `mcp(kestrel-docs/*)`),
- **`ask` gates** on stateful boundaries (`command(git push)`, `mcp(kestrel-db/*)`), and
- **Hard `deny` rules** on destructive actions and secrets (`command(git push --force)`, `command(rm -rf)`, `command(sudo)`, `read_file(.env)`, `write_file(.git/)`, `mcp(kestrel-db/drop_table)`),

rather than running unrestricted — because one poisoned test fixture could wipe a repository or exfiltrate local credentials if every shell call auto-approved.

## 3. Local Guardrails vs. Central Enterprise Control

| Dimension | Local Machine Guardrails (Antigravity CLI) | Central Enterprise Control (Cloud Sandboxes) |
|---|---|---|
| **Primary mechanism** | Native OS sandbox + `settings.json` rules + execution modes | Gemini Enterprise admin policies + **Cloud Workstations** + **Agent Sandbox on GKE** |
| **Execution host** | Individual developer endpoint (local credentials & local network egress) | Managed VPC-private cloud VMs or kernel-isolated gVisor / microVM Kubernetes Pods |
| **Central enforcement** | Per-laptop defense-in-depth (developer controls local config) | Org-enforced golden images, IAM, `Outside of file access policy: Deny`, MCP allowlists, audit logs, default-deny `NetworkPolicy` |
| **When to choose** | Fast local iteration on trusted/semi-trusted repos (`$0.00` cloud cost) | Regulated enterprises, untrusted code execution, strict VPC-private/data-residency/kernel isolation requirements |

## 4. Section 2.1 Exam Traps to Watch For

1. **Precedence never depends on JSON order or mode:** `Deny` always overrides `Ask` and `Allow`, and a broader `Ask` overrides a narrower `Allow`. Even `--dangerously-skip-permissions` respects explicit `deny` rules.
2. **A local laptop sandbox (or local container on a laptop) is NEVER central enterprise control:** When a scenario requires central golden images, VPC-private isolation, or kernel-isolated untrusted execution, select **Cloud Workstations** or **Agent Sandbox on GKE** (covered in Lesson 3.8).
3. **`auto` mode is personal-account only:** Business and enterprise accounts (including Antigravity in Gemini Enterprise) do not offer `auto` mode; administrators configure `Sandbox mode`, `Outside of file access policy: Deny`, `Terminal auto-execution: Require review | Proceed in sandbox`, MCP allowlists, and `unsandboxed(...)` rules instead.
