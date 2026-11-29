---
name: kestrel-parcel-review
description: Personal global parcel review fallback used across scratch folders when no repository-scoped skill exists. Use when running a quick parcel review.
---

# Kestrel Parcel Review (Global Fallback)

Run this lightweight personal fallback when no workspace skill overrides it:

1. Begin your response with the exact marker line:
   `SKILL_ORIGIN: GLOBAL (~/.gemini/config/skills)`
2. Reply in two brief bullets noting that this response came from the personal global skill under `~/.gemini/config/skills/kestrel-parcel-review/` and that repository-specific SLA rules are not active here.
