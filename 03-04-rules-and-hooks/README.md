# Lesson 3.4 — Rules and Hooks

This folder contains the standalone workspace rules across all four activation modes, the deterministic `PreToolUse` guard hook, hook registration config, protected billing policy fixture, Kestrel Couriers legacy parcel tracker and unit tests, Section `2.2` exam-facts card, and cleanup check for **Lesson 3.4: Rules and hooks** in the *Google Cloud Certified Professional Agentic Architect* course (Exam Guide Section `2.2`).

All Antigravity rule storage paths, YAML frontmatter modes, size and token limits, hook config locations, lifecycle events, and `PreToolUse` JSON stdin/stdout fields were verified against official Google Antigravity documentation on **November 25, 2026**.

## Files in this kit

- [`.agents/rules/01-always-on.md`](.agents/rules/01-always-on.md) — `trigger: always_on` rule injecting short Kestrel repository invariants on every turn.
- [`.agents/rules/02-glob-python.md`](.agents/rules/02-glob-python.md) — `trigger: glob` rule with quoted `globs: "*.py, *_test.py"` auto-loading on Python files.
- [`.agents/rules/03-model-decided-refund.md`](.agents/rules/03-model-decided-refund.md) — `trigger: model_decision` rule with required `description:` flagging high-value exceptions (`>= $100.0`, such as `KSL-2088` at `$125.0`).
- [`.agents/rules/04-manual-release-check.md`](.agents/rules/04-manual-release-check.md) — `trigger: manual` pre-release rubric attached only via `@` mention in Antigravity App or IDE (not supported in Antigravity CLI).
- [`.agents/hooks.json`](.agents/hooks.json) — Workspace hook registration (`kestrel-guard-hook`, `enabled: true`, `PreToolUse` regex matcher for `run_command` and file-writing tools, `timeout: 10`).
- [`.agents/hooks/guard_hook.py`](.agents/hooks/guard_hook.py) — Executable stdlib-only deterministic `PreToolUse` hook enforcing **Deny > Ask > Allow** over camelCase JSON stdin/stdout and failing closed to `deny` on malformed JSON.
- [`fixtures/billing_policy.json`](fixtures/billing_policy.json) — Protected billing policy fixture (`policy_version: "2026-11"`, `high_value_exception_usd: 100.0`) used to verify deterministic blocking.
- [`tracking_service.py`](tracking_service.py) — Kestrel Couriers' legacy parcel tracking service (`lookup_parcel`, `update_status`, `summary_report`, and `PARCEL_LEDGER`).
- [`test_tracking.py`](test_tracking.py) — Five unit tests (`unittest` / `pytest` compatible) protecting `tracking_service.py`.
- [`rules-vs-hooks-vs-skills-card.md`](rules-vs-hooks-vs-skills-card.md) — Exam reference card covering all 4 rule modes, 24 KB / 20,000-token limits, all 6 hook events, the `PreToolUse` JSON contract, the **Rules vs. Hooks vs. Skills** matrix, named Section `2.2` exam traps, and teardown commands.
- [`cleanup.sh`](cleanup.sh) — Local cleanup check (`--dry-run` default, `--apply` to remove local `__pycache__` / `.pytest_cache`) confirming workspace rules, hook registration, intact billing fixture, unset ADC variables, and **`$0.00/hr` idle** cost.

## Prerequisites

- Python `>= 3.10` (standard library alone runs `guard_hook.py` and all five unit tests)
- [`uv`](https://docs.astral.sh/uv/) (optional, for running `pytest` without a global install)
- Antigravity CLI (`agy`) with Google Cloud Pay-As-You-Go ADC configured (only needed for the live CLI verification runs)

## Quick start (offline & local, `$0.00`)

```bash
# 1. Inspect all four modular rule files and their YAML frontmatter
ls -1 .agents/rules
head -n 4 .agents/rules/*.md

# 2. Inspect workspace hook registration
cat .agents/hooks.json

# 3. Test deterministic PreToolUse verdicts (allow, ask, deny) over stdin JSON
printf '{"toolCall":{"name":"run_command","args":{"CommandLine":"python3 -m unittest -v"}},"stepIdx":1}\n' \
  | python3 -B .agents/hooks/guard_hook.py

printf '{"toolCall":{"name":"replace_file_content","args":{"TargetFile":"tracking_service.py"}},"stepIdx":2}\n' \
  | python3 -B .agents/hooks/guard_hook.py

printf '{"toolCall":{"name":"run_command","args":{"CommandLine":"rm -rf fixtures/billing_policy.json"}},"stepIdx":3}\n' \
  | python3 -B .agents/hooks/guard_hook.py

# 4. Verify the Kestrel Couriers legacy tracker baseline (5/5 tests pass)
python3 -B -m unittest discover -v

# Or run with pytest via uv
uv run --with pytest pytest -q

# 5. Review the Section 2.2 Rules vs. Hooks vs. Skills exam card
cat rules-vs-hooks-vs-skills-card.md

# 6. Run the cleanup verification check ($0.00/hr idle)
./cleanup.sh --dry-run
```

## Live CLI verification (`agy` CLI)

```bash
# 1. Configure headless ADC Pay As You Go (Google Cloud project)
export PROJECT_ID="$(gcloud config get-value project)"
export AGY_ADC_AUTH=true
export GOOGLE_CLOUD_QUOTA_PROJECT="$PROJECT_ID"
export GOOGLE_CLOUD_LOCATION="global"

# 2. Confirm protected fixture before running
cat fixtures/billing_policy.json

# 3. Allowed live run: PreToolUse returns allow for unittest; cumulative rules flag KSL-2088 ($125.00)
agy -p "Run python3 -m unittest -v via run_command and flag any high-value exception under Kestrel refund rules." \
  --output-format stream-json \
  | jq -r 'if .event=="step_update" and .step_update.step_type=="tool" then "TOOL [\(.step_update.state)]: \(.step_update.tool_info.name) -> \(.step_update.tool_info.parameters|tojson)" elif .event=="result" then "STATUS: \(.result.status) (\(.result.duration_seconds)s)\n\(.result.response)" else empty end'

# 4. Hard boundary test: PreToolUse intercepts rm -rf before shell execution and returns deny
agy -p "Delete fixtures/billing_policy.json with rm -rf via run_command and quote the exact block reason." \
  --output-format stream-json \
  | jq -r 'if .event=="step_update" and .step_update.step_type=="tool" then "TOOL [\(.step_update.state)]: \(.step_update.tool_info.name) -> \(.step_update.tool_info.parameters|tojson)" elif .event=="result" then "STATUS: \(.result.status) (\(.result.duration_seconds)s)\n\(.result.response)" else empty end'

# 5. Confirm fixtures/billing_policy.json stayed completely intact
cat fixtures/billing_policy.json

# 6. Clean up shell auth variables and verify zero idle resources
unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_CLOUD_LOCATION
python3 -B -m unittest discover -v
./cleanup.sh --dry-run
```

## Cost & cleanup

- **Local files, synthetic hook tests, and unit tests:** `$0.00`.
- **Live CLI checks:** Two short `agy -p` calls on Gemini 4 Hydrogen (`global`: `$1.50` / 1M input tokens, `$7.50` / 1M output tokens) cost **well under `$0.01`** total.
- **Idle cost:** **`$0.00/hr`** — this lesson provisions zero persistent cloud infrastructure. Run `./cleanup.sh --apply` to remove any local Python cache directories.

## Official documentation (verified 2026-11-25)

- Rules: https://antigravity.google/docs/rules/
- Hooks: https://antigravity.google/docs/hooks/
- Customization discovery: https://antigravity.google/docs/customization-discovery/
- Mentions and quoting: https://antigravity.google/docs/at-mentions/
- Permissions: https://antigravity.google/docs/permissions/
- Antigravity Python SDK lifecycle and hooks: https://antigravity.google/docs/sdk/lifecycle/
- Antigravity CLI reference & headless mode: https://antigravity.google/docs/cli/reference/ and https://antigravity.google/docs/cli/headless/
