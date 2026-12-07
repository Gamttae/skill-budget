# skill-budget

Check how much of the skill listing your `SKILL.md` descriptions use, before descriptions get dropped silently.

## Why

Claude Code lists every skill as `name: description` in the system prompt. Limits that apply, per the
[Claude Code skills docs](https://code.claude.com/docs/en/skills) as quoted in
[anthropics/skills#2048](https://github.com/anthropics/skills/issues/2048):

- the Agent Skills spec caps `description` at 1024 characters
- the listing cuts `description` + `when_to_use` at 1,536 characters
- the whole listing has a budget of about 1% of the context window; past it, descriptions are dropped and only names stay

Users hit this with no warning: [anthropics/claude-code#59921](https://github.com/anthropics/claude-code/issues/59921)
reports 36 skills listed with no description. This tool measures it.

## Usage

```
python3 scripts/skill_budget.py                       # scans ~/.claude/skills
python3 scripts/skill_budget.py ~/.claude/skills .claude/skills --json
python3 scripts/skill_budget.py --context-tokens 1000000 --budget-percent 1
```

Output: total characters listed, estimated budget, per-skill findings, and the heaviest listings to trim first.
Exit code 1 if anything is over a limit.

The budget is an estimate: context tokens x 4 chars per token x percent. Adjust with `--context-tokens` and `--budget-percent`
if your setup differs. The exact budget rules belong to your agent; check its docs.

## Install as a skill

Copy this folder to `~/.claude/skills/`, `~/.codex/skills/` or `~/.gemini/skills/`.

## Tests

```
python3 -m unittest discover tests
```

MIT licensed.
