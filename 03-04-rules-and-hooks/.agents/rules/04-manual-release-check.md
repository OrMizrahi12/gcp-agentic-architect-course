---
trigger: manual
description: "Explicit @-mentioned pre-release audit rubric for Kestrel Couriers changes (Antigravity App and IDE)."
---

# Kestrel Pre-Release Audit Rubric

- Confirm `python3 -m unittest -v` passes with zero skipped or failing tests.
- Confirm `fixtures/billing_policy.json` has zero unintended edits in `git diff`.
- Confirm no credentials, tokens, or temporary debug print statements remain in tracked Python files.
- Note: `trigger: manual` rules never auto-load; attach them via `@` mention in Antigravity App or IDE (Antigravity CLI does not support rule `@` mentions).
