# Lesson 3.7 — Sandbox on Your Machine: Permissions and Execution Modes

This folder contains the starter **Antigravity CLI** sandbox configuration, schema-validated permission precedence evaluator, Kestrel Couriers legacy tracking service and unit tests, the Section `2.1` cheat sheet, lesson study notes, and the safe-by-default cleanup script for **Lesson 3.7: Sandbox on your machine: permissions and execution modes** in the *Google Cloud Certified Professional Agentic Architect* course (Exam Guide **Section 2.1**).

All Antigravity CLI terminal sandbox primitives, `v1.4.4+` container fallback behavior, `settings.json` JSON Schema (`https://antigravity.google/schemas/v1/settings.json`), `action(target)` rule grammar, implicit file rules, execution modes (`default`, `accept-edits`, `auto`, `plan`), headless CI behavior (`agy -p`), and Gemini Enterprise / Cloud Workstations / GKE Agent Sandbox comparisons were verified against official documentation on **November 25, 2026**.

## Files in this kit

- [`settings.sandbox.json`](settings.sandbox.json) — Schema-validated Antigravity CLI configuration enabling the native OS terminal sandbox (`enableTerminalSandbox: true`, `toolPermission: "proceed-in-sandbox"`, `allowNonWorkspaceAccess: false`, `agentMode: ""`) with scoped `permissions.allow`, `permissions.ask`, and `permissions.deny` arrays for Kestrel Couriers.
- [`verify_precedence.py`](verify_precedence.py) — Executable standard-library evaluator that validates `settings.sandbox.json` against Antigravity's documented schema rules and proves all six live Kestrel test cases (`Deny > Ask > Allow`, shell command-substitution exact-match guardrail, implicit `deny read_file -> deny write_file`, and MCP wildcard vs. explicit `deny`).
- [`test_precedence.py`](test_precedence.py) — Standalone `unittest` suite covering schema validation, strict `Deny > Ask > Allow` precedence, shell substitution guardrails (`$(...)`, backticks, `<(...)`, `git -c core.pager=...`), implicit file rules, path/domain/MCP matching, and `cleanup.sh --dry-run`.
- [`tracking_service.py`](tracking_service.py) and [`test_tracking.py`](test_tracking.py) — Kestrel Couriers' legacy parcel tracking service and 5-test unit test suite used as the local repository target.
- [`sandbox-and-modes-cheat-sheet.md`](sandbox-and-modes-cheat-sheet.md) — Concise Section `2.1` exam reference covering native OS sandbox primitives, rule syntax and precedence, the execution modes matrix, all three named exam traps, and `$0.00` teardown.
- [`lesson-notes.md`](lesson-notes.md) — Structured architectural study notes, worked decision rationale, and exam-prep takeaways.
- [`cleanup.sh`](cleanup.sh) — Safe-by-default local cleanup script (`--dry-run` default, `--apply` to restore `~/.gemini/antigravity-cli/settings.json.bak`, or `--apply --remove-staged` to remove a lab-staged `settings.json` that matches `settings.sandbox.json`, keeping cloud spend at **`$0.00/hr`**).

## Prerequisites

- **Offline lab (`$0.00`):** Python `>= 3.10`, `bash`, and optionally `jq` for pretty-printing JSON.
- **Optional live CLI check:** Antigravity CLI (`agy`) installed locally. Normal model inference applies only if you run live prompts with `agy -p`.

## Quick start (offline verification, `$0.00`)

```bash
# 1. Inspect the top-level sandbox keys in settings.sandbox.json
head -n 8 settings.sandbox.json

# 2. Inspect the allow / ask / deny permission lists (or use cat if jq is not installed)
jq '.permissions' settings.sandbox.json

# 3. Prove Deny > Ask > Allow, shell substitution guardrails, implicit file deny, and MCP precedence
python3 -B verify_precedence.py --config settings.sandbox.json

# 4. Run the full standalone unit test suite (tracking service + permission precedence + cleanup check)
python3 -B -m unittest discover -v

# 5. Verify clean local teardown ($0.00/hr idle)
bash cleanup.sh --dry-run
```

## Optional: stage `settings.sandbox.json` for local Antigravity CLI

```bash
# Back up any existing CLI settings before staging the lab config
CFG="$HOME/.gemini/antigravity-cli/settings.json"
mkdir -p "$(dirname "$CFG")"
[ -f "$CFG" ] && cp "$CFG" "${CFG}.bak"
cp settings.sandbox.json "$CFG"

# Inspect CLI execution mode and sandbox flags
agy --help | grep -E "mode|sandbox|dangerously"

# Run a read-only headless check inside the sandbox (zero file edits)
agy --sandbox --mode=plan \
  -p "List the Python files in this repo and propose one test without editing files." \
  --output-format json

# Restore your original CLI settings when finished
bash cleanup.sh --apply
```

## Cost & cleanup

- **Local sandbox, config, and unit tests:** **`$0.00`**.
- **Idle cloud resources provisioned in this lesson:** **none (`$0.00/hr`)**.
- **Cleanup:** Run `bash cleanup.sh --dry-run` to preview, then `bash cleanup.sh --apply` if you staged `~/.gemini/antigravity-cli/settings.json`.

## Official documentation (verified 2026-11-25)

- Antigravity Terminal sandbox: https://antigravity.google/docs/sandbox/
- Antigravity Permissions: https://antigravity.google/docs/permissions/
- Antigravity CLI settings JSON Schema: https://antigravity.google/schemas/v1/settings.json
- Antigravity Choose an execution mode: https://antigravity.google/docs/cli/modes/
- Antigravity Headless mode & CLI reference: https://antigravity.google/docs/cli/headless/ and https://antigravity.google/docs/cli/reference/
- Antigravity Enterprise & Settings: https://antigravity.google/docs/enterprise/ and https://antigravity.google/docs/settings/
- Gemini Enterprise AI developer tools settings: https://docs.cloud.google.com/gemini/enterprise/docs/ai-developer-tools-settings
- Cloud Workstations agent-optimized development: https://docs.cloud.google.com/workstations/docs/agent-optimized-development
- About Agent Sandbox on GKE: https://docs.cloud.google.com/kubernetes-engine/docs/concepts/machine-learning/agent-sandbox
