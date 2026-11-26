# Module 3 · Lesson 3.13 — Exam Drill: Coding Agents

Interactive terminal drill and verified elimination sheet for **Google Cloud Certified Professional Agentic Architect — Exam Guide Section 2** (`2.1`, `2.2`).

## Included Files

- `section2_drill.py` — Standalone Python 3 interactive terminal drill (zero external dependencies) covering 5 original Section 2 exam scenarios, step-by-step constraint isolation, distractor elimination across all 15 wrong options, verified answers, and the 5-trap summary scorecard.
- `section2-elimination-sheet.md` — Complete written study sheet with the two-axis elimination matrix (Axis 1: Sandbox Choice × Axis 2: Steering / Customization Choice), Claude Code on Google Cloud and Agents CLI quick splits, the 4-way Plugins/Extensions disambiguation table, all five named Section 2 exam traps, every question's full elimination rubric, and official documentation links.

## Quick Start

Run the interactive drill in your terminal (Python 3.10+):

```bash
python3 section2_drill.py
```

### Controls

- `Enter` / `Space` — Reveal the deciding constraint, eliminate wrong options one by one, and verify the answer
- `b` — Step backward
- `1`–`5` — Jump directly to Questions 1–5
- `s` — Open the `5 / 5 VERIFIED` scorecard
- `q` — Exit

### Useful Flags

```bash
# Print the completed 5-trap scorecard directly
python3 section2_drill.py --scorecard

# Print the verified solution frame for a single question (1-5)
python3 section2_drill.py --question 3

# Non-interactive automated preview
python3 section2_drill.py --auto-preview --delay 0.8
```

## Five Named Section 2 Exam Traps Covered

1. **Trap 1:** Rules (`AGENTS.md`, `.agents/rules/*.md`, capped at 24 KB/file and 20,000 tokens) are probabilistic guidance — deterministic pre-execution blocks require a `PreToolUse` hook in `.agents/hooks.json` (never `settings.json`), while large reusable procedures belong in `.agents/skills/<name>/SKILL.md` for progressive disclosure.
2. **Trap 2:** Antigravity's local OS sandbox (`agy --sandbox`) defends one developer laptop, never central multi-tenant CI. Use **Cloud Workstations** for interactive VPC developers needing a golden image and persistent `/home` disk, and **GKE Sandbox** (`gVisor` / microVM) + **Agent Sandbox** warm pools and default-deny `NetworkPolicy` for ephemeral untrusted CI runs.
3. **Trap 3:** **Google-managed Agent Platform** (`CLAUDE_CODE_USE_VERTEX=1`, `roles/aiplatform.user`) keeps Google as sole data processor with VPC-SC, CMEK, and FedRAMP High, whereas **Anthropic-managed** (`CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1`, `roles/claude.user`, `wrkspc_...`) makes Anthropic the data processor. Always pin GA Claude 5.5 models on `global`, `us`, or `eu` (unpinned defaults hit Opus 5.5 at 2× cost and retired Sonnet 4.5, and `us-east5` serves Claude 4.6 and earlier only).
4. **Trap 4:** Permission precedence is strictly **`Deny > Ask > Allow`** regardless of JSON order; `auto` mode is blocked on business and Gemini Enterprise accounts; `roles/discoveryengine.agentspaceAdmin` cannot use AI developer tools without `roles/discoveryengine.agentspaceUser`; and deleting a Skill Registry `skillId` triggers a **24-hour name cooldown** (update revisions with `UpdateSkill`).
5. **Trap 5:** Never merge blind `Turbo` refactors or security patches — lock with characterization tests, profile with `cProfile`, write a failing PoC regression test, and review every diff hunk. **Agents CLI** (`agents-cli`) is a lifecycle tool *for* coding agents (installing 7 skills via `uvx google-agents-cli setup`), running non-interactive **agent mode** (default / `-y`) in CI vs. interactive **human mode** (`-i`).
