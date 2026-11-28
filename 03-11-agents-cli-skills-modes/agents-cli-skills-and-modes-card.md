# Agents CLI: Skills, Modes, and Exam Traps Card (Lesson 3.11)

Verified against `google-agents-cli v1.16.0` and official docs on `2026-11-26`.

## 1. The 7 Bundled Skills (`uvx google-agents-cli setup`)

| Skill                           | Role in Antigravity / Coding Agent       | Pillar      |
|---------------------------------|------------------------------------------|-------------|
| google-agents-cli-workflow      | Always-active 8-phase lifecycle & spec   | Build / All |
| google-agents-cli-scaffold      | create, scaffold enhance/upgrade         | Build/Scale |
| google-agents-cli-adk-code      | ADK Python & Go APIs, tools, callbacks   | Build       |
| google-agents-cli-eval          | Datasets, judges, eval run/compare       | Optimize    |
| google-agents-cli-deploy        | Agent Runtime, Cloud Run, GKE, Identity  | Scale/Gov   |
| google-agents-cli-publish       | publish gemini (ADK vs A2A), Registry    | Govern      |
| google-agents-cli-observability | Cloud Trace, content logs, BQ analytics  | Opt / Gov   |

Install scopes: default global (~/.agents/skills + Antigravity symlinks in
~/.gemini/config/skills and ~/.gemini/antigravity-cli/skills); project-only
with --workspace; targeted agent with --agent <name>; preview with --dry-run.

## 2. Agent Mode vs. Human Mode (No --agent-mode Flag!)

| Dimension    | Agent Mode (Programmatic Default)        | Human Mode (Interactive/Direct) |
|--------------|------------------------------------------|---------------------------------|
| How driven   | Coding agent reads 7 skills & runs CLI   | Developer runs CLI in terminal  |
| Missing flag | Fails fast (exit 2) with exact fixes     | -i / --interactive prompts      |
| Defaults     | -y / --yes / --auto-approve or flags     | Choose template, target, region |
| Output       | --json (info, infra show); stdout JSON   | Aligned human tables & progress |
|              | & stderr progress logs (publish gemini)  | output                          |
| Auth safety  | login w/o -i exits 2; use login --status | agents-cli login -i opens auth  |

## 3. Resolving the Exam Guide's "Plugins" Wording (Section 3.1)

No official Agents CLI page uses the exact phrase "Agents CLI plugins."
In today's docs (v1.16.0), three distinct concepts map to that wording:

1. Skill-bundle plugin manifests (coding-agent install):
   google/agents-cli ships plugin.json (agent-plugins.org schema),
   .claude-plugin/plugin.json, and gemini-extension.json ("Bundles skills for
   the agent development lifecycle"), plus npx skills add google/agents-cli.

2. Agents CLI Extensions (CLI customization, Experimental v1alpha1):
   agents-cli-extension.yaml overrides/adds CLI commands and can bundle extra
   skills (agents-cli extension add). Cannot override core repair commands:
   info, login, setup, update, install, extension.

3. ADK Runtime Plugins (inside deployed agent code):
   BasePlugin subclasses registered on ADK App/Runner -- e.g., --bq-analytics
   wires the BigQuery Agent Analytics Plugin into your agent (Module 4).

## 4. Five Recurring Exam Traps (Sections 2.2 & 3.1)

1. Trap 1 -- Treating Agents CLI as a coding agent:
   Agents CLI is a lifecycle toolkit FOR coding agents (Antigravity, Claude
   Code, Codex), never a coding agent itself.

2. Trap 2 -- Looking for --agent-mode / --human-mode flags:
   Neither flag exists. Programmatic non-interactive mode is default (-y and
   --json); -i / --interactive opts into human prompts.

3. Trap 3 -- Assuming agents-cli setup pins skills to your CLI version:
   Default setup fetches skills from GitHub main. Pin both with
   uv tool install google-agents-cli==X.Y.Z + --skills-source .../tree/vX.Y.Z
   (and note: agents-cli update moves off the pin).

4. Trap 4 -- Confusing the three "plugin/extension" layers:
   Root manifests (plugin.json), Agents CLI command extensions
   (agents-cli-extension.yaml), and ADK BasePlugin (--bq-analytics) differ.

5. Trap 5 -- Assuming bare login or deploy prompts silently:
   Without -i, login fails fast with exit 2 and deploy stops unless you pass
   --project or --no-confirm-project.
