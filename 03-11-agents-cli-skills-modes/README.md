# Lesson 3.11 — Agents CLI: Skills, Agent Mode and Human Mode

This folder contains the standalone local lab scripts and four-section exam reference card for **Lesson 3.11: Agents CLI: skills, agent mode and human mode** in the *Google Cloud Certified Professional Agentic Architect* course.

All CLI behavior, install scopes, seven bundled `google-agents-cli-*` skill names, strict programmatic fail-fast rules (`exit 2`), `-y` / `--json` / `-i` flags, root plugin manifests (`plugin.json`, `.claude-plugin/plugin.json`, `gemini-extension.json`), experimental `v1alpha1` Agents CLI extensions (`agents-cli-extension.yaml`), and ADK `BasePlugin` (`--bq-analytics`) mapping were verified live against `google-agents-cli v1.16.0` and official documentation on **November 26, 2026**.

## Files in this kit

- [`install-and-verify.sh`](install-and-verify.sh) — Safe dry-run preview (`--dry-run`, default) contrasting global scope (`~/.agents/skills` + Antigravity symlinks under `~/.gemini/config/skills/` and `~/.gemini/antigravity-cli/skills/`) vs. project-scoped `--workspace`, plus live installation (`--apply` or `--workspace`) and version/skill verification with `AGENTS_CLI_TELEMETRY=0`.
- [`compare_modes.sh`](compare_modes.sh) — Runs the exact same `agents-cli create`, `agents-cli info`, and `agents-cli login` commands side by side across **Programmatic Agent Mode** (default strict fail-fast `exit 2`, explicit flags + `-y`, pure `--json` on `stdout`) and **Interactive Human Mode** (opt-in `-i` / `--interactive` template picker and aligned human tables). Supports `--section strict|agent|human|info|login|all` and `--live-human`.
- [`agents-cli-skills-and-modes-card.md`](agents-cli-skills-and-modes-card.md) — Concise Exam Guide Sections `2.2` and `3.1` reference card covering all 7 bundled skills, the Agent Mode vs. Human Mode comparison matrix, the 3-layer resolution of Section `3.1`'s "plugins" wording, and 5 recurring exam traps.
- [`cleanup.sh`](cleanup.sh) — Idempotent local cleanup script (`--dry-run` default, `--apply` to remove `./demo-workspace`, optional `--workspace-skills` to remove `./.agents/skills`) confirming `$0.00` cloud spend.

## Prerequisites

- [`uv` / `uvx`](https://docs.astral.sh/uv/) (required; installs `google-agents-cli` on Python `>= 3.11`)
- Node.js (`npx`, recommended for installing the 7 bundled coding-agent skills via `npx skills`)
- Python 3 (used only for compact terminal formatting and JSON parsing in the demo scripts)

## Quick start (local, `$0.00` cloud spend)

```bash
# 1. Preview global vs. --workspace setup without changing disk
./install-and-verify.sh --dry-run

# 2. Install Agents CLI and link all 7 skills (or pass --workspace for project-only skills)
./install-and-verify.sh --apply

# 3. Compare Agent Mode vs. Human Mode on the same commands
./compare_modes.sh --section strict   # Missing --agent exits 2 immediately (no hang)
./compare_modes.sh --section login    # Bare login without -i exits 2
./compare_modes.sh --section agent    # Explicit flags + -y exits 0 deterministically
./compare_modes.sh --section human    # Opt-in -i interactive template picker
./compare_modes.sh --section info     # Aligned human table vs. agents-cli info --json

# 4. Review the four-section exam reference card
cat agents-cli-skills-and-modes-card.md

# 5. Clean up local scratch workspace ($0.00 cloud spend)
./cleanup.sh --dry-run
./cleanup.sh --apply
```

### Pinning CLI version and skills together (recommended for team repos)

Default `agents-cli setup` fetches skills from GitHub `main` independently of your installed CLI version, and `agents-cli update` moves off a pin. To pin both together:

```bash
uv tool install google-agents-cli==1.16.0
agents-cli setup --workspace --skip-auth \
  --skills-source https://github.com/google/agents-cli/tree/v1.16.0
```

## Cost & cleanup

- **Local execution cost:** `$0.00` (all previews, scaffolds, and mode checks run locally with `AGENTS_CLI_TELEMETRY=0` and zero Google Cloud resources provisioned).
- Run `./cleanup.sh --apply` to remove `./demo-workspace` cleanly.

## Official documentation (verified 2026-11-26)

- **Agents CLI Getting Started:** https://google.github.io/agents-cli/guide/getting-started/
- **Agents CLI Skills Reference:** https://google.github.io/agents-cli/reference/skills/
- **Agents CLI Security & Trust:** https://google.github.io/agents-cli/guide/security/
- **Agents CLI Command Reference:** https://google.github.io/agents-cli/cli/
- **Agents CLI Extensions (`v1alpha1`):** https://google.github.io/agents-cli/guide/extensions/
- **Agents CLI Repository (`google/agents-cli`):** https://github.com/google/agents-cli
- **Google Developers Blog — Agent Mode & Human Mode:** https://developers.googleblog.com/agents-cli-in-agent-platform-create-to-production-in-one-cli/
- **ADK Agents CLI Quickstart:** https://adk.dev/get-started/agents-cli/
- **Gemini Enterprise Agent Platform — ADK Quickstart:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/agents/quickstart-adk
