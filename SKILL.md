---
name: skill-budget
description: Use when skills are not triggering, when adding many skills or plugins, or when the user asks whether SKILL.md descriptions are too long or are being dropped from the skill listing.
---

# skill-budget

Measures the skill listing against Claude Code's budget.

Run `python3 scripts/skill_budget.py [dirs...] [--plugins dirs...] [--context-tokens N] [--json]`.
Pass the real context size: the budget is 1% of it (1M tokens = 40,000 chars).

## Where the numbers come from

| Number | Status |
|--------|--------|
| description max 1024 chars | spec (agentskills.io/specification) |
| description + when_to_use cut at 1,536 chars | documented (code.claude.com/docs/en/skills) |
| listing budget 1% of context; least-invoked dropped first | documented |
| absolute chars (200k tokens at 4 chars/token = 8,000) | estimate |

## Report

Give the total, the budget and its source, each skill over a limit, and the heaviest skills. Plugin skills are counted but cannot be edited: say so, do not list them as trim targets.

## Fixes

1. Trim the heaviest descriptions; put the trigger in the first sentence.
2. Set low-use skills to `"name-only"` in `skillOverrides`.
3. Raise `skillListingBudgetFraction` or set `SLASH_COMMAND_TOOL_CHAR_BUDGET`.
4. `/doctor` in Claude Code shows a live estimate.
