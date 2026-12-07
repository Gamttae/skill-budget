---
name: skill-budget
description: Use when skills are not triggering, when adding many skills or plugins, or when the user asks whether SKILL.md descriptions are too long or are being dropped from the skill listing.
---

# skill-budget

Run `python3 scripts/skill_budget.py [dirs...] [--json]`. Report the total against the estimated budget, each skill over the 1024 or 1536 character limit, and the heaviest listings. Suggest trimming those first and putting the trigger condition in the first sentence. The budget is an estimate; say so.
