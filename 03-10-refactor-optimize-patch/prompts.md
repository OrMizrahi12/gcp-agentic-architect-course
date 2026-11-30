# Coding Agent Prompts — Kestrel Dispatch Lab (L3.10)

Structured, review-gated prompts for Antigravity CLI (`agy`) or Claude Code
on Google Cloud. Always run inside a sandbox and start in plan/review mode.

## 1. Plan & Refactor Behind Characterization Tests

```bash
agy --sandbox --mode=plan -p \
  "Inspect before/dispatch_service.py and tests/test_dispatch_service.py. \
   Propose a decomposition of process_manifest_batch into focused helpers \
   without changing public signatures or outputs. Do not edit files yet." \
  --output-format json | jq '{status, duration_seconds, response}'
```

Interactive follow-up in `default` (`request-review`) mode:

```text
Refactor process_manifest_batch into validation, lookup, and row-formatting
helpers. Preserve exact behavior, keep every line under 78 characters, and
run tests/test_dispatch_service.py after each diff I approve.
```

## 2. Profile & Optimize Runtime Bottleneck

```bash
python3 benchmark.py --profile-before
```

Prompt (in `default` mode after measuring baseline):

```text
cProfile shows process_manifest_batch spends almost all its time scanning
customer_tiers and hub_rules inside the parcel loop. Pre-index both lists
by account_id and hub_code keeping first-match semantics, then re-run
tests/test_dispatch_service.py and benchmark.py to verify identical sha256
output parity and measured speedup.
```

## 3. Security Regression Test First, Then Patch

```text
Write failing regression tests in tests/test_security_regression.py for:
1. SQL injection in find_parcel_note (payload: "KSL-1042' OR '1'='1").
2. Relative ("../escaped_secret.txt") and absolute path traversal in
   export_receipt.
Run the tests first to confirm they fail on before/dispatch_service.py.
Then patch find_parcel_note with a parameterized SQLite query and patch
export_receipt with Path.resolve().is_relative_to(base_dir). Re-run both
test suites and stop for manual diff review.
```

## 4. Persistent Workspace Rule (`.agents/rules/dispatch-safety.md`)

```markdown
---
trigger: always_on
---
- Lock existing behavior with characterization tests before refactoring.
- Never interpolate variables into SQL strings; use parameterized queries.
- Validate export paths with Path.resolve().is_relative_to(base_dir).
- Measure before and after any performance change with benchmark.py.
```
