---
trigger: glob
globs: "*.py, *_test.py"
description: "Python type-annotation and defensive-copy rules for Kestrel Couriers tracking modules."
---

# Kestrel Python Module Rules

- Include `from __future__ import annotations` and explicit parameter and return type annotations on every public function.
- Return defensive copies of mutable parcel records (including the `history` list) so callers cannot mutate `PARCEL_LEDGER` directly.
- Use Python standard-library modules (`unittest`, `copy`, `json`, `pathlib`) inside `kestrel-legacy` unless a task explicitly approves a third-party dependency.
