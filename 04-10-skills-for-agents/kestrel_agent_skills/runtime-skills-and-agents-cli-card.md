# Exam Section 3.1 Card: Runtime Agent Skills & Agents CLI

## 1. Coding-Agent Skills vs Runtime Agent Skills (CORE CONTRAST)

| Dimension | Coding-Agent Skills (L3.3/L3.11) | Runtime Skills (L4.10) |
|---|---|---|
| Who reads? | Antigravity / Claude Code / Codex | Deployed ADK Agent |
| Loaded via | `uvx google-agents-cli setup` | `ADK SkillToolset` |
| Purpose | Scaffold, eval, deploy your repo | Domain tasks at runtime |
| Location | `~/.agents/skills`, Antigravity | `skills/` or Registry |

## 2. ADK SkillToolset Progressive Disclosure (`google-adk 2.15.1`)

- **L1 Metadata (`name` + `description`):** YAML frontmatter in `SKILL.md`
  (kebab-case `<= 64` ch, folder MUST match `name`).
  - `SkillDiscoveryMode.EAGER`: injects `<available_skills>` XML into the
    system prompt (fast for small, stable local catalogs).
  - `SkillDiscoveryMode.LAZY` (2.15.1 default): exposes `list_skills` tool
    so large or changing catalogs stay out of the base prompt.
- **L2 Instructions (`SKILL.md` body):** pulled ONLY when the model calls
  `load_skill(skill_name=...)`; untouched skills stay unloaded (`0 B`).
- **L3 Resources (`references/`, `assets/`, `scripts/`):** pulled on demand
  via `load_skill_resource(skill_name, file_path)`; `run_skill_script` is
  exposed ONLY when a `code_executor`/`environment` + `scripts/` exist.
- **Enterprise Scale (`GCPSkillRegistry`, Preview, ADK Python 1.27+):**
  pass `registry=GCPSkillRegistry(project_id, location)` to `SkillToolset`
  to add `search_skills` (auto-filters local duplicates) and cache remote
  skills in session state (needs outbound network; offline falls back).

## 3. Exam 3.1 "Plugins" Wording — Verified 3-Layer Map (`2026-11-26`)

No official Agents CLI doc uses "Agents CLI plugins." Map it cleanly:
1. **Skill-bundle manifests (`plugin.json`, `.claude-plugin/plugin.json`,
   `gemini-extension.json`):** bundle the 7 coding-agent skills.
2. **Agents CLI Extensions (`v1alpha1`, experimental):**
   `agents-cli-extension.yaml` + `agents-cli extension add|list|remove`
   adds/overrides CLI commands (never overrides `info`, `login`, `setup`,
   `update`, `install`, `extension`).
3. **ADK Runtime `BasePlugin` (L4.6):** global `App(plugins=[...])`
   callbacks inside your deployed agent (e.g. `--bq-analytics`).

## 4. Agents CLI (`v1.16.0`) — Agent Mode vs Human Mode

- **Agent Mode (DEFAULT, programmatic):** fails fast with **exit code 2**
  when required flags are omitted (never hangs CI/coding agents on stdin);
  pass explicit flags, `-y` / `--yes`, and `--json` (`info --json`).
- **Human Mode (OPT-IN `-i` / `--interactive`):** guided prompts and
  aligned terminal tables (`scaffold enhance -i`, `login -i`).
- **No `--agent-mode` or `--human-mode` flag exists.**

## 5. Four Named Section 3.1 Exam Traps

- **TRAP 1 — Coding vs Runtime skills:** `agents-cli setup` installs skills
  for your coding agent, NOT into your deployed ADK agent (`SkillToolset`).
- **TRAP 2 — Fake `--plugin` / `--agent-mode` flags:** Neither flag exists;
  programmatic mode is the default (`-y`, `--json`, `exit 2`) while `-i`
  opts into human prompts; "plugins" = manifests, extensions, BasePlugin.
- **TRAP 3 — Monolithic prompt vs Progressive Disclosure:** Stuffing 20
  playbooks into one system prompt bloats every turn; `SkillToolset` keeps
  unused L2 instructions and L3 references at 0 tokens until matched.
- **TRAP 4 — Folder mismatch & offline registry:** `load_skill_from_dir`
  fails if folder name != frontmatter `name`; `GCPSkillRegistry` requires
  outbound network access to Agent Platform/Registry endpoints.
