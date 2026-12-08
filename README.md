# skill-budget

Check how much of Claude Code's skill listing your `SKILL.md` descriptions use, before descriptions get dropped silently.
## Install

```bash
pip install skill-budget
# or, without pip (needs Python 3.9+ on PATH):
npx skill-budget
```


## Why

Claude Code lists every skill as `name: description` in the system prompt. Where each number comes from:

| Number | Status | Source |
|--------|--------|--------|
| `description` max 1024 chars | spec | [Agent Skills specification](https://agentskills.io/specification) |
| `description` + `when_to_use` cut at 1,536 chars per entry | documented | [Claude Code skills docs](https://code.claude.com/docs/en/skills); configurable with `skillListingMaxDescChars` |
| listing budget = 1% of the model's context window | documented | Claude Code skills docs, "Skill descriptions are cut short" section (see the [zh-CN page](https://code.claude.com/docs/zh-CN/skills)) |
| over budget, descriptions are dropped from the least-invoked skills first; names always stay | documented | same section |
| budget in absolute characters | **estimate** | assumes a 200k-token context at about 4 chars per token = 8,000 chars |

[anthropics/claude-code#59921](https://github.com/anthropics/claude-code/issues/59921) is a user report of the silent drop
(36 skills listed with no description).

## Set your context size

The 1% rule is documented, the absolute number depends on your model. **Pass `--context-tokens`**:

```
python3 scripts/skill_budget.py --context-tokens 1000000     # 1M context = 40,000 chars
```

The tool also reads, in this order: `--budget-chars`, the `SLASH_COMMAND_TOOL_CHAR_BUDGET` environment variable (a fixed
character count), then `skillListingBudgetFraction` from `~/.claude/settings.json` or `.claude/settings.json`
(`skillListingMaxDescChars` is read too). The output names the source it used.

## Usage

```
python3 scripts/skill_budget.py                                  # scans ~/.claude/skills
python3 scripts/skill_budget.py ~/.claude/skills .claude/skills --json
python3 scripts/skill_budget.py --plugins ~/.claude/plugins      # counted toward the total, never ranked
```

Output: total characters and a token estimate (chars / 4), the budget and its source, findings labeled SPEC or
DOCUMENTED, and the heaviest of your own skills to trim first. Each entry is counted as name + 2 characters (`: `) +
description. If `description` is missing, the first non-empty body line is measured, as the docs say Claude Code does.
Plugin skills are summed but listed separately because you cannot edit them. Works offline, reading files on disk.
Exit codes: 0 fine, 1 over a limit, 2 a path does not exist.

## If you are over budget

Trimming the heaviest descriptions frees budget for the rest. The documented remedies: set low-use skills to
`"name-only"` in `skillOverrides`, raise `skillListingBudgetFraction` (for example `0.02`), or pin a size with
`SLASH_COMMAND_TOOL_CHAR_BUDGET`. Claude Code's `/doctor` gives a live estimate of the listing cost.

## Related tools

[claude-skills-doctor](https://github.com/gulmezeren2-byte/claude-skills-doctor) (`skilldoctor`) covers the same budget and much more
(whole-system scan, plugins, `skillOverrides`, PyPI package, GitHub Action). skill-budget is a minimal zero-dependency,
single-file alternative that reads plain directories, so it also works on Codex or Gemini skill layouts. Use claude-skills-doctor if you want the full health check.

"Documented" above means the Claude Code docs as read on 2026-12-07; docs can change, so re-check the numbers there.

## Install as a skill

Copy this folder to `~/.claude/skills/`, `~/.codex/skills/` or `~/.gemini/skills/`.

## Tests

```
python3 -m unittest discover tests
```

MIT licensed.
