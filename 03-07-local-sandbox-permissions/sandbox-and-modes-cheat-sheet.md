# Sandbox, Permissions & Execution Modes Cheat Sheet (Lesson 3.7)

Verified against official Google Antigravity & Google Cloud documentation on 2026-11-25.

## 1. Local Terminal Sandbox & CLI Settings (`~/.gemini/antigravity-cli/settings.json`)

| Operating System | Native Sandbox Primitive | Default Boundary |
|---|---|---|
| **Linux** | Kernel namespaces (isolates FS, hides host procs, cuts off net) | RW workspace + temp + build caches; RO `/usr`, `/etc`; blocks `~/.ssh`, `.env`; **no outbound network** unless allowed via `read_url(...)` |
| **macOS** | `sandbox-exec` (Seatbelt SBPL profiles) | Same workspace RW + system RO + zero-network default |
| **Windows** | Process security environments (`AppContainer`, Win 11 24H2+ Aug 2026+) | Workspace RW; user profile isolated; no VM or container image to manage |

Key CLI settings (`$schema`: `https://antigravity.google/schemas/v1/settings.json`):
- `"enableTerminalSandbox": true` — turns OS terminal sandbox on (`agy --sandbox` overrides for one session).
- `"toolPermission": "proceed-in-sandbox"` — runs sandboxed commands without prompting; asks outside (`request-review` default | `proceed-in-sandbox` | `always-proceed` | `strict`).
- `"allowNonWorkspaceAccess": false` — keeps file access inside the project unless explicitly allowed.
- **Container fallback (`v1.4.4+`):** On Linux hosts/containers that block unprivileged user namespaces, `--sandbox` has no effect, `proceed-in-sandbox` falls back to `request-review`, and `auto` mode is hidden.

## 2. Permission Rule Grammar & Precedence (`Deny > Ask > Allow`)

Unified syntax: `action(target)` under `permissions.allow`, `permissions.ask`, `permissions.deny`.
- **Actions:** `command(prefix|regex:pat|*)`, `read_file(path|*)`, `write_file(path|*)`, `read_url(domain|*)`, `execute_url(domain|*)`, `download_url(domain|*)` (App), `mcp(server/tool|server/*|*)`, `unsandboxed(prefix|regex:pat)` (**business/enterprise accounts only**).
- **Precedence:** **`Deny > Ask > Allow`** — ALWAYS, regardless of JSON order, rule specificity, or execution mode.
- **Implicit file rules:** Allowing `write_file(path)` grants `read_file(path)`; **denying `read_file(path)` blocks `write_file(path)`**.
- **Exact-match shell guardrail:** Command substitution `$(...)`, backticks, `<(...)`, `$((...))`, brace expansion `{a,b}`, or `git -c core.pager=...` disable prefix matching and fall back to **Ask** unless matched verbatim.

## 3. Execution Modes (`--mode`, `agentMode`, `Shift + Tab`) & Headless CI

| Mode / Override | File Edits | Terminal Commands | Best For & Restrictions |
|---|---|---|---|
| `default` (`""`) | Interactive diff review | Follows `toolPermission` (`request-review`) | Sensitive changes, careful code review |
| `accept-edits` | Auto-approved in workspace | Still prompts per policy/rules | Trusted refactors while gating shell calls |
| `auto` (default since v1.5.7 where available) | Auto-approved in workspace | Runs in sandbox; auto-checks outside | Autonomous personal work; **NOT available for business/enterprise accounts** |
| `plan` (`/plan`) | Read-only planning first | Inspects and proposes plan | Unfamiliar repos, architecture design |
| Headless (`agy -p`) | Policy-driven, no TTY | Unapproved `Ask` actions are **soft-denied** (exit 0 + stderr notice) | CI pipelines: pin `--mode`, `--sandbox`, scoped `allow`/`deny` rules (avoid `--dangerously-skip-permissions`) |

## 4. Named Exam Traps (Section 2.1)

1. **Trap 1 — Precedence is ALWAYS `Deny > Ask > Allow`:**
   - Rule order in `settings.json` never changes priority. A broader `ask: command(*)` still overrides `allow: command(git)`, and `deny: command(git push --force)` blocks even when `allow: command(git)` and `ask: command(git push)` both match (and even under `--dangerously-skip-permissions`!).
2. **Trap 2 — A local sandbox on a laptop is NOT central enterprise control:**
   - Antigravity's OS terminal sandbox (or a local container on a laptop) provides **defense-in-depth on one machine**, while code still executes on an endpoint with local credentials and local network access.
   - Regulated teams requiring centrally managed golden images, VPC-private networking, or kernel-isolated untrusted code execution must choose **Cloud Workstations** (managed VPC dev VMs with `IdleAction.SUSPEND` + keep-alive hooks) or **Agent Sandbox on GKE** (gVisor/microVM Pods, default-deny `NetworkPolicy`, `SandboxWarmPool`).
3. **Trap 3 — `auto` mode is NOT available for business/enterprise accounts:**
   - Antigravity in Gemini Enterprise disables `auto` mode; admins enforce `Sandbox mode`, `Outside of file access policy: Deny`, `Terminal auto-execution: Proceed in sandbox` or `Require review`, MCP allowlists, and `unsandboxed(...)` prompts instead.

## 5. Cost & Cleanup

- **Lab cost:** `$0.00` for local Antigravity terminal sandbox and `settings.json` rules (model inference only when invoking `agy` prompts).
- **Cleanup:** Restore your backed-up `~/.gemini/antigravity-cli/settings.json` and run `~/kestrel-lab/scripts/cleanup.sh --dry-run` to confirm zero idle paid cloud resources.
