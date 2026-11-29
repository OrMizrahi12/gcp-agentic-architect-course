# Lesson 3.3 — Custom Skills

This folder contains the standalone workspace skill bundle, shared-global collision fallback, Kestrel Couriers legacy parcel tracker, unit tests, Section `2.1` / `2.2` precedence & exam-trap reference card, and cleanup check for **Lesson 3.3: Custom skills** in the *Google Cloud Certified Professional Agentic Architect* course (Exam Guide Sections `2.1` and `2.2`).

All skill paths, progressive disclosure tiers, collision precedence rules, and rules-vs-skills limits were verified against official Google Antigravity documentation on **November 25, 2026**.

## Files in this kit

- [`.agents/skills/kestrel-parcel-review/SKILL.md`](.agents/skills/kestrel-parcel-review/SKILL.md) — Workspace-scoped custom skill with YAML frontmatter (`name` + third-person `description`) and `SKILL_ORIGIN: WORKSPACE (.agents/skills)` marker.
- [`.agents/skills/kestrel-parcel-review/references/sla-checklist.md`](.agents/skills/kestrel-parcel-review/references/sla-checklist.md) — Tier 3 reference checklist (`SLA-01`, `SLA-02`, `SLA-03`) loaded on demand when the skill activates.
- [`.agents/skills/kestrel-parcel-review/scripts/check_sla_fields.py`](.agents/skills/kestrel-parcel-review/scripts/check_sla_fields.py) — Executable black-box static SLA checker (`--help` first) that verifies `VALID_STATUSES`, catches high-value exception `KSL-2088` (`$125.0`, `LAX-HUB-04`), and flags module-level mutable `PARCEL_LEDGER`.
- [`global-skill/kestrel-parcel-review/SKILL.md`](global-skill/kestrel-parcel-review/SKILL.md) — Identical-name personal fallback (`SKILL_ORIGIN: GLOBAL (~/.gemini/config/skills)`) for reproducing the live workspace-vs-global collision test.
- [`tracking_service.py`](tracking_service.py) — Kestrel Couriers' legacy parcel tracking service (`lookup_parcel`, `update_status`, `summary_report`, and global mutable `PARCEL_LEDGER`).
- [`test_tracking.py`](test_tracking.py) — Five unit tests (`unittest` / `pytest` compatible) protecting `tracking_service.py`.
- [`skills-precedence-card.md`](skills-precedence-card.md) — Exam reference card covering skill anatomy, verified paths across App/CLI/IDE/SDK, 3-tier progressive disclosure, 4-level name-collision precedence (+ plugin `<plugin>:<skill>`, CLI-only caveat, and legacy workflows), the **Skills vs. Rules** exam trap, and teardown commands.
- [`cleanup.sh`](cleanup.sh) — Local cleanup check (`--dry-run` default, `--apply` to remove local `__pycache__` / `.pytest_cache`) verifying global skill removal, workspace skill preservation, ADC environment variables, and **`$0.00/hr` idle** cost.

## Prerequisites

- Python `>= 3.10` (standard library alone runs all five unit tests and `check_sla_fields.py`)
- [`uv`](https://docs.astral.sh/uv/) (optional, for running `pytest` without a global install)
- Antigravity CLI (`agy`) with Google Cloud Pay-As-You-Go ADC configured (only needed for live progressive-disclosure and collision runs)

## Quick start (offline & local, `$0.00`)

```bash
# 1. Inspect the workspace skill layout
find .agents/skills -maxdepth 3 | sort

# 2. Run the black-box SLA helper (--help first, then inspect tracking_service.py)
python3 -B .agents/skills/kestrel-parcel-review/scripts/check_sla_fields.py --help
python3 -B .agents/skills/kestrel-parcel-review/scripts/check_sla_fields.py tracking_service.py

# 3. Verify the Kestrel Couriers legacy tracker baseline (5/5 tests pass)
python3 -B -m unittest discover -v

# Or run with pytest via uv
uv run --with pytest pytest -q

# 4. Review the precedence & Skills-vs-Rules exam card
cat skills-precedence-card.md

# 5. Run the cleanup verification check ($0.00/hr idle)
./cleanup.sh --dry-run
```

## Live progressive disclosure & collision lab (`agy` CLI)

```bash
# 1. Configure headless ADC Pay As You Go (Google Cloud project)
export PROJECT_ID="$(gcloud config get-value project)"
export AGY_ADC_AUTH=true
export GOOGLE_CLOUD_QUOTA_PROJECT="$PROJECT_ID"
export GOOGLE_CLOUD_LOCATION="global"

# 2. Tier 1 Discovery only (unrelated prompt skips SKILL.md and sla-checklist.md)
agy -p "List the 3 public functions in tracking_service.py in one sentence." \
  --output-format stream-json \
  | jq -r 'if .event=="step_update" and .step_update.step_type=="tool" and .step_update.state=="DONE" then "TOOL: \(.step_update.tool_info.name) -> \(.step_update.tool_info.parameters|tojson)" elif .event=="result" then "STATUS: \(.result.status) (\(.result.duration_seconds)s)\n\n\(.result.response)" else empty end'

# 3. Tier 2 Activation + Tier 3 Execution (matching Kestrel SLA prompt loads SKILL.md + references/sla-checklist.md)
agy -p "Review tracking_service.py against Kestrel's parcel SLA checklist." \
  --output-format stream-json \
  | jq -r 'if .event=="step_update" and .step_update.step_type=="tool" and .step_update.state=="DONE" then "TOOL: \(.step_update.tool_info.name) -> \(.step_update.tool_info.parameters|tojson)" elif .event=="result" then "STATUS: \(.result.status) (\(.result.duration_seconds)s)\n\n\(.result.response)" else empty end'

# 4. Install the identical-name fallback in shared global scope and verify it from /tmp
mkdir -p ~/.gemini/config/skills
cp -r global-skill/kestrel-parcel-review ~/.gemini/config/skills/
(cd /tmp && agy -p "/kestrel-parcel-review" --output-format json | jq -r '.response')

# 5. Reproduce the live name collision inside this workspace (Workspace wins over Shared Global)
agy -p "/kestrel-parcel-review tracking_service.py" --output-format json \
  | jq -r '"STATUS: \(.status) (\(.duration_seconds)s)\n\n\(.response)"'

# 6. Clean up temporary global test skill and shell auth variables
rm -r ~/.gemini/config/skills/kestrel-parcel-review
unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_CLOUD_LOCATION
python3 -B -m unittest discover -v
./cleanup.sh --dry-run
```

## Cost & cleanup

- **Local files, static SLA check, and unit tests:** `$0.00`.
- **Live CLI checks:** Four short `agy -p` calls on Gemini 4 Hydrogen (`global`: `$1.50` / 1M input tokens, `$7.50` / 1M output tokens) cost **well under `$0.01`** total.
- **Idle cost:** **`$0.00/hr`** — this lesson provisions zero persistent cloud infrastructure. Run `./cleanup.sh --apply` to remove any local Python cache directories.

## Official documentation (verified 2026-11-25)

- Agent skills: https://antigravity.google/docs/skills/
- Customization discovery & precedence: https://antigravity.google/docs/customization-discovery/
- Rules: https://antigravity.google/docs/rules/
- Plugins & Build plugins: https://antigravity.google/docs/plugins/
- Workflows to skills migration: https://antigravity.google/docs/migration/workflows-to-skills/
- Antigravity Python SDK tools & skills: https://antigravity.google/docs/sdk/tools/
- Antigravity CLI headless mode & commands: https://antigravity.google/docs/cli/headless/
