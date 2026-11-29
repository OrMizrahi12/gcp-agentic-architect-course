# Sample Headless Verification Task (`claude -p`)

Once Claude models are enabled in Model Garden and `verify_vertex_claude_env.py`
reports `READY`, run Claude Code in non-interactive headless mode from this folder:

```bash
claude -p "Inspect sla_router.py and summarize how surcharges and hazmat signoff work in 3 bullets. Do not edit files."
```

Or run an interactive refactor behind the existing test suite:

```bash
claude -p "Extract shared surcharge calculation in sla_router.py into a helper function and run python3 -m unittest discover -s . -v to verify."
```
