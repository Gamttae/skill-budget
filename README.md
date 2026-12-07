# skill-budget

Check how much of the skill listing your `SKILL.md` descriptions use, before descriptions get dropped silently.

## Why

Claude Code lists every skill as `name: description` in the system prompt. What is known:

| Number | Status | Source |
|--------|--------|--------|
| `description` max 1024 chars | spec | Agent Skills spec, see [anthropics/skills#2048](https://github.com/anthropics/skills/issues/2048) |
| `description` + `when_to_use` cut at 1,536 chars in the listing | documented | [Claude Code skills docs](https://code.claude.com/docs/en/skills) |
| total listing budget | **estimate from observed behavior, not a documented number** | [anthropics/claude-code#59921](https://github.com/anthropics/claude-code/issues/59921) |

In #59921, lengthening one description to about 800 characters made another skill's description disappear, and shortening it
brought it back: a shared budget. The default estimate here is 1% of a 200k-token context at 4 chars per token (8,000 chars).
Treat it as a guide and set your own with `--budget-chars`.

Users hit this with no warning: [anthropics/claude-code#59921](https://github.com/anthropics/claude-code/issues/59921)
reports 36 skills listed with no description. This tool measures it.

## Usage

```
python3 scripts/skill_budget.py                       # scans ~/.claude/skills
python3 scripts/skill_budget.py ~/.claude/skills .claude/skills --json
python3 scripts/skill_budget.py --plugins ~/.claude/plugins   # counted toward the total, never ranked
python3 scripts/skill_budget.py --budget-chars 12000
```

Output: total characters and a token estimate (chars / 4), the estimated budget, findings labeled SPEC or DOCUMENTED,
and the heaviest of your own skills to trim first. Plugin skills (`--plugins`) are summed but listed separately because
you cannot edit them. Exit code 1 if anything is over a limit. Works offline, reading only files on disk.

## Install as a skill

Copy this folder to `~/.claude/skills/`, `~/.codex/skills/` or `~/.gemini/skills/`.

## Tests

```
python3 -m unittest discover tests
```

MIT licensed.
