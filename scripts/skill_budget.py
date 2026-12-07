#!/usr/bin/env python3
"""skill-budget: measure how much of Claude Code's skill listing your SKILL.md descriptions use.

Claude Code lists each skill as "name: description" (this tool assumes 2 extra chars per
entry for the ": "). Where each number comes from:
  - description max 1024 chars: Agent Skills spec, https://agentskills.io/specification (spec)
  - description + when_to_use cut at 1,536 chars per entry: Claude Code docs,
    https://code.claude.com/docs/en/skills (documented; configurable with skillListingMaxDescChars)
  - listing budget = 1% of the model's context window: Claude Code docs, skills page,
    "Skill descriptions are cut short" section (documented; e.g. https://code.claude.com/docs/zh-CN/skills).
    Over budget, Claude Code drops descriptions starting with the least-invoked skills.
    Names always stay.
  - ABSOLUTE chars: assume a 200k-token context at ~4 chars/token (8,000 chars). This is an
    ESTIMATE. Use --context-tokens (1M context = 40,000 chars), --budget-chars, the
    SLASH_COMMAND_TOOL_CHAR_BUDGET env var (read automatically), or skillListingBudgetFraction
    from settings.json (read automatically). Claude Code's /doctor gives a live estimate.
Plugin skills count toward the total but cannot be edited, so they are listed separately
and never ranked as trim candidates. Zero dependencies, offline.
"""
import argparse, json, os, sys

SPEC_CAP = 1024
LISTING_CAP = 1536
CHARS_PER_TOKEN = 4  # rough estimate
ENTRY_OVERHEAD = 2   # ": " between name and description


def _unquote(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def parse_frontmatter(text):
    """Return (data, body). Top-level scalar keys; folded (>) and literal (|) blocks are joined."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.startswith("\ufeff"):
        text = text[1:]
    if not text.startswith("---"):
        return {}, text
    rest = text[3:].lstrip("\n")
    end = rest.find("\n---")
    if end < 0:
        return {}, text
    head = rest[:end]
    tail = rest[end + 4:]
    body = tail.split("\n", 1)[1] if "\n" in tail else ""
    data, key, buf, mode = {}, None, [], None

    def flush():
        if key is not None:
            sep = "\n" if mode == "|" else " "
            data[key] = sep.join(s.strip() for s in buf).strip()

    for line in head.splitlines():
        if line and not line[0].isspace() and ":" in line:
            flush()
            key, v = line.split(":", 1)
            key, v = key.strip(), v.strip()
            if v in (">", "|", ">-", "|-"):
                mode, buf = v[0], []
            else:
                mode, buf = None, [_unquote(v)]
        elif key is not None:
            buf.append(line)
    flush()
    return data, body.lstrip("\n")


def find_skills(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and x != "node_modules")
        if "SKILL.md" in files:
            yield os.path.join(d, "SKILL.md")


def measure(path, listing_cap=LISTING_CAP):
    with open(path, encoding="utf-8") as f:
        fm, body = parse_frontmatter(f.read())
    name = fm.get("name") or os.path.basename(os.path.dirname(os.path.abspath(path)))
    desc = fm.get("description", "")
    fallback = False
    if not desc:  # docs: if omitted, the first non-empty line of the markdown content is used
        for line in body.splitlines():
            if line.strip():
                desc, fallback = line.strip(), True
                break
    when = fm.get("when_to_use", "")
    listed = desc + (" " + when if when else "")
    return {"name": name, "path": path, "description_chars": len(desc), "fallback": fallback,
            "listing_chars": len(listed),
            "listed_chars": min(len(listed), listing_cap) + len(name) + ENTRY_OVERHEAD}


def tokens(chars):
    return (chars + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN


def shorten_paths(paths, keep=2):
    """Name up to `keep` paths, then a count; --json has the full list."""
    if len(paths) <= keep:
        return ", ".join(paths)
    return "%s and %d more" % (", ".join(paths[:keep]), len(paths) - keep)


def analyze(skills, budget_chars, plugin_skills=(), listing_cap=LISTING_CAP):
    plugin_skills = list(plugin_skills)
    total = sum(s["listed_chars"] for s in skills) + sum(s["listed_chars"] for s in plugin_skills)
    findings = []
    for s in skills:
        if s["description_chars"] == 0:
            findings.append((s["name"], "no description and empty body: Claude only sees the name"))
        elif s["fallback"]:
            findings.append((s["name"], "no description: the first body line is listed instead, add a real one"))
        if s["description_chars"] > SPEC_CAP and not s["fallback"]:
            findings.append((s["name"], "SPEC: description is %d chars, spec cap is %d" % (s["description_chars"], SPEC_CAP)))
        if s["listing_chars"] > listing_cap:
            findings.append((s["name"], "DOCUMENTED: description + when_to_use is %d chars, listing cuts at %d" % (s["listing_chars"], listing_cap)))
    top = sorted(skills, key=lambda s: s["listed_chars"], reverse=True)
    plugin_chars = sum(s["listed_chars"] for s in plugin_skills)
    return {"skills": len(skills), "plugin_skills": len(plugin_skills), "plugin_chars": plugin_chars,
            "total_chars": total, "total_tokens_est": tokens(total), "budget_chars": budget_chars,
            "over_budget": total > budget_chars,
            "used_percent": round(100.0 * total / budget_chars, 1) if budget_chars else None,
            "findings": findings, "heaviest": [(s["name"], s["listed_chars"]) for s in top[:10]]}


def read_settings():
    """Return (fraction, max_desc_chars) from settings.json files (project overrides user)."""
    fraction = max_chars = None
    for p in (os.path.expanduser("~/.claude/settings.json"), ".claude/settings.json"):
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(d.get("skillListingBudgetFraction"), (int, float)):
            fraction = float(d["skillListingBudgetFraction"])
        if isinstance(d.get("skillListingMaxDescChars"), int):
            max_chars = d["skillListingMaxDescChars"]
    return fraction, max_chars


def resolve_budget(args, env, settings_fraction):
    """Return (chars, source). Order: --budget-chars, env var, settings/--budget-percent fraction."""
    if args.budget_chars:
        return args.budget_chars, "--budget-chars"
    raw = env.get("SLASH_COMMAND_TOOL_CHAR_BUDGET", "")
    if raw.isdigit() and int(raw) > 0:
        return int(raw), "SLASH_COMMAND_TOOL_CHAR_BUDGET"
    if args.budget_percent is not None:
        fraction, src = args.budget_percent / 100.0, "--budget-percent"
    elif settings_fraction:
        fraction, src = settings_fraction, "skillListingBudgetFraction in settings.json"
    else:
        fraction, src = 0.01, "default 1% of context (documented)"
    return int(args.context_tokens * CHARS_PER_TOKEN * fraction), src


def main(argv=None):
    p = argparse.ArgumentParser(description="Measure the skill listing budget")
    p.add_argument("paths", nargs="*", default=[os.path.expanduser("~/.claude/skills")])
    p.add_argument("--plugins", nargs="*", default=[], help="plugin skill dirs: counted, not ranked")
    p.add_argument("--context-tokens", type=int, default=200000, help="model context window in tokens (default 200000; 1M = 40,000 chars)")
    p.add_argument("--budget-percent", type=float, default=None, help="listing budget as %% of context (documented default 1)")
    p.add_argument("--budget-chars", type=int, help="set the budget directly in characters")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    missing = [x for x in a.paths + a.plugins if not os.path.exists(x)]
    if missing:
        for m in missing:
            print("error: %s: no such file or directory" % m, file=sys.stderr)
        return 2
    s_fraction, s_cap = read_settings()
    cap = s_cap or LISTING_CAP
    budget, source = resolve_budget(a, os.environ, s_fraction)

    def load(roots):
        out = []
        for root in roots:
            files = [root] if os.path.isfile(root) else sorted(find_skills(root))
            out.extend(measure(f, cap) for f in files)
        return out

    r = analyze(load(a.paths), budget, load(a.plugins), cap)
    r["budget_source"] = source
    r["sources"] = list(a.paths)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print("%d skills from %s (+%d plugin skills you cannot edit, %d chars), %d chars listed (~%d tokens)" % (
            r["skills"], shorten_paths(a.paths), r["plugin_skills"], r["plugin_chars"], r["total_chars"], r["total_tokens_est"]))
        print("budget %d chars (~%d tokens), %s%% used. Source: %s. The 1%% rule is documented; the absolute number assumes a %d-token context at ~4 chars/token (estimate)." % (
            budget, tokens(budget), r["used_percent"], source, a.context_tokens))
        for n, m in r["findings"]:
            print("  %s: %s" % (n, m))
        if r["heaviest"]:
            print("heaviest of your skills (trim these first):")
            for n, c in r["heaviest"]:
                print("  %5d chars (~%d tokens)  %s" % (c, tokens(c), n))
        if r["over_budget"]:
            print("OVER BUDGET: Claude Code drops descriptions from the least-invoked skills first.")
            print("Fixes: trim the heaviest above, set low-use skills to \"name-only\" in skillOverrides, raise skillListingBudgetFraction, or set SLASH_COMMAND_TOOL_CHAR_BUDGET. /doctor shows a live estimate.")
    return 1 if (r["over_budget"] or r["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
