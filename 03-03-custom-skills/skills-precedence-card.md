# Antigravity Custom Skills — Paths, Progressive Disclosure & Precedence Card

Verified against official Google Antigravity documentation on **2026-11-25** (`antigravity.google/docs/skills/`, `docs/customization-discovery/`, `docs/rules/`, `docs/plugins/`, `docs/migration/workflows-to-skills/`).

---

## 1. Skill Anatomy & YAML Frontmatter

A skill is a directory bundle following the open Agent Skills standard (`agentskills.io`) containing a required `SKILL.md` file plus optional helper folders:

```text
kestrel-parcel-review/
├── SKILL.md                  # Required YAML frontmatter + workflow instructions
├── references/               # Optional domain checklists, schemas, templates
│   └── sla-checklist.md
└── scripts/                  # Optional helper scripts (invoke with --help first)
    └── check_sla_fields.py
```

| Frontmatter field | Required | Behavior |
|---|---|---|
| `description` | **Yes** | Third-person summary of what the skill does and when to trigger it; read at Discovery. |
| `name` | No | Lowercase hyphenated identifier; defaults to the folder name if omitted. |

- **Scan depth:** Antigravity scans `skills/` **one level deep** (`skills/<skill-name>/SKILL.md`). Nested folders are skipped unless explicitly listed in a `.agents/skills.json` discovery manifest.
- **Slash commands:** Every discovered skill automatically becomes `/<skill-name>` in the App and CLI (`agy`). Run `/skills` to inspect loaded skills and `/skills reload` to rescan disk without restarting.

---

## 2. Verified Workspace vs. Global Paths (as of 2026-11-25)

| Scope | Primary Path | Shared Across Surfaces? | Git-Committed? |
|---|---|---|---|
| **Workspace** | `<workspace-root>/.agents/skills/<skill-name>/SKILL.md` *(also walks parent folders up to `.git` root; legacy `.agent/skills/` supported)* | App, CLI (`agy`), IDE | **Yes** (team-shared) |
| **Global (Shared)** | `~/.gemini/config/skills/<skill-name>/SKILL.md` *(legacy IDE path `~/.gemini/antigravity/skills/` supported)* | App, CLI (`agy`), IDE | No (personal machine) |
| **Plugin-bundled** | `~/.gemini/config/plugins/<plugin>/skills/` or `.agents/plugins/<plugin>/skills/` | App, CLI (`agy`), IDE | Plugin-versioned |
| **CLI-only override folders** | `~/.gemini/antigravity-cli/skills/` ("Global") and `~/.gemini/skills/` ("Shared") | **CLI (`agy`) only** *(App does NOT read these)* | No |
| **Python SDK** | `LocalAgentConfig(skills_paths=["/path/to/skill-or-parent"])` | SDK (`google-antigravity`) | Configurable |

---

## 3. Progressive Disclosure (3-Tier Load Model)

| Tier | Stage | What Loads into Context | When It Loads |
|---|---|---|---|
| **Tier 1** | **Discovery** | Skill `name` + `description` only | Every turn (keeps baseline prompt lean) |
| **Tier 2** | **Activation** | Full `SKILL.md` body | Only when task matches description or `/<skill-name>` is invoked |
| **Tier 3** | **Execution** | Files in `references/` & black-box runs of `scripts/` (`--help` first) | Only when the activated workflow calls for them |

---

## 4. Name-Collision Precedence Order (Highest Wins)

When two skills share the exact same `name`, Antigravity keeps **one** in this priority order:

1. **Repo personal folder** — if configured in `<repo-root>/.gemini/config.json` (`"personal_customization_dir": "people/{user}"`).
2. **Workspace** — `.agents/skills/<name>/SKILL.md` (and `.agents/skills.json` manifests).
3. **Global (Shared)** — `~/.gemini/config/skills/<name>/SKILL.md` (and `~/.gemini/config/skills.json`).
4. **Built-in skills** — default Antigravity skills.

**Three exam-critical exceptions:**
- **Plugins never collide:** Plugin skills are namespaced `<plugin>:<skill>`, so they coexist cleanly alongside workspace and global skills.
- **CLI-only folders caveat:** In `agy`, skills in `~/.gemini/antigravity-cli/skills/` and `~/.gemini/skills/` override even workspace skills and ignore manifest `exclude` lists. Standardize personal cross-surface skills in `~/.gemini/config/skills/` so App and CLI behave identically.
- **Legacy workflows:** Skills take precedence over deprecated `.agents/workflows/<name>.md` files with the same name.

---

## 5. Named Exam Trap: Skills vs. Rules (Sections 2.1 & 2.2)

| Dimension | Custom Skills (`SKILL.md`) | Always-On Rules (`AGENTS.md` / `.agents/rules/*.md`) |
|---|---|---|
| **Best for** | Multi-step, task-specific workflows & checklists with helper scripts | Persistent coding constraints and architectural invariants |
| **Context loading** | **Progressive disclosure** (metadata upfront; body & assets on demand) | **Injected every turn** (`always_on`; up to 24 KB/file, 20,000-token total rules budget) |
| **Name collisions** | **Override by precedence** (Repo personal > Workspace > Global > Built-in) | **Cumulative** — every discovered rule combines; rules never override each other |
| **Explicit trigger** | Autonomous match or `/<skill-name>` slash command | `trigger`: `always_on`, `model_decision`, `glob`, or `manual` (`@`-mention in App) |

**Exam rule of thumb:** If a question asks how to give a coding agent a specialized multi-step audit or migration procedure without inflating every unrelated turn's context window, choose a **custom skill** (not an always-on rule in `AGENTS.md`).

---

## 6. Lab Cost & Cleanup Steps

- **Storage cost:** Local skill folders cost **$0**.
- **Live verification cost:** Four short `agy -p` calls on Gemini 4 Hydrogen (`global`: `$1.50`/1M input, `$7.50`/1M output) cost **well under $0.01** total with **zero idle cloud resources**.
- **Cleanup commands:**
  ```bash
  rm -rf ~/.gemini/config/skills/kestrel-parcel-review
  unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_CLOUD_LOCATION
  cd ~/kestrel-lab/kestrel-legacy && python3 -m unittest -v
  cd ~/kestrel-lab && ./scripts/cleanup.sh --dry-run
  ```
