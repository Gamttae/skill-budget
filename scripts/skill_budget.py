#!/usr/bin/env python3
"""skill-budget: measure how much of the skill listing your SKILL.md descriptions use.

Claude Code lists each skill as "name: description". Numbers and their source:
  - 1024 chars: Agent Skills spec cap on description (spec).
  - 1,536 chars: Claude Code cuts description + when_to_use in the listing
    (documented at https://code.claude.com/docs/en/skills).
  - Total listing budget: NOT documented as a number. anthropics/claude-code#59921
    observed that past some total, descriptions are dropped and only names stay.
    The budget here is an ESTIMATE based on observed behavior (default: 1% of a
    200k-token context at 4 chars per token). Adjust it with --budget-chars.
Plugin skills count toward the total but you cannot edit them, so they are listed
separately and never ranked as trim candidates. Zero dependencies.
"""
import argparse, json, os, sys

SPEC_CAP = 1024
LISTING_CAP = 1536
CHARS_PER_TOKEN = 4  # rough estimate


def parse_frontmatter(text):
    """Return a dict of top-level scalar keys; folded/block scalars (>, |) are joined."""
    if not text.startswith("---"):
        return {}
    rest = text[3:].lstrip("\r\n")
    end = rest.find("\n---")
    if end < 0:
        return {}
    lines = rest[:end].splitlines()
    data, key, buf, mode = {}, None, [], None

    def flush():
        if key is not None:
            sep = "\n" if mode == "|" else " "
            data[key] = sep.join(s.strip() for s in buf).strip()

    for line in lines:
        if line and not line[0].isspace() and ":" in line:
            flush()
            key, v = line.split(":", 1)
            key, v = key.strip(), v.strip()
            if v in (">", "|", ">-", "|-"):
                mode, buf = v[0], []
            else:
                mode, buf = None, [v.strip('"').strip("'")]
        elif key is not None:
            buf.append(line)
    flush()
    return data


def find_skills(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in (".git", "node_modules")]
        if "SKILL.md" in files:
            yield os.path.join(d, "SKILL.md")


def measure(path):
    with open(path, encoding="utf-8") as f:
        fm = parse_frontmatter(f.read())
    name = fm.get("name") or os.path.basename(os.path.dirname(os.path.abspath(path)))
    desc = fm.get("description", "")
    when = fm.get("when_to_use", "")
    listed = (desc + (" " + when if when else ""))
    return {"name": name, "path": path, "description_chars": len(desc),
            "listing_chars": len(listed), "listed_chars": min(len(listed), LISTING_CAP) + len(name) + 2}


def tokens(chars):
    return (chars + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN


def analyze(skills, budget_chars, plugin_skills=()):
    plugin_skills = list(plugin_skills)
    total = sum(s["listed_chars"] for s in skills) + sum(s["listed_chars"] for s in plugin_skills)
    findings = []
    for s in skills:
        if s["description_chars"] == 0:
            findings.append((s["name"], "no description: Claude only sees the name"))
        if s["description_chars"] > SPEC_CAP:
            findings.append((s["name"], "SPEC: description is %d chars, spec cap is %d" % (s["description_chars"], SPEC_CAP)))
        if s["listing_chars"] > LISTING_CAP:
            findings.append((s["name"], "DOCUMENTED: description + when_to_use is %d chars, listing cuts at %d" % (s["listing_chars"], LISTING_CAP)))
    top = sorted(skills, key=lambda s: s["listed_chars"], reverse=True)
    plugin_chars = sum(s["listed_chars"] for s in plugin_skills)
    return {"skills": len(skills), "plugin_skills": len(plugin_skills), "plugin_chars": plugin_chars,
            "total_chars": total, "total_tokens_est": tokens(total), "budget_chars": budget_chars,
            "over_budget": total > budget_chars, "used_percent": round(100.0 * total / budget_chars, 1) if budget_chars else None,
            "findings": findings, "heaviest": [(s["name"], s["listed_chars"]) for s in top[:10]]}


def main(argv=None):
    p = argparse.ArgumentParser(description="Measure skill description budget")
    p.add_argument("paths", nargs="*", default=[os.path.expanduser("~/.claude/skills")])
    p.add_argument("--plugins", nargs="*", default=[], help="plugin skill dirs: counted, not ranked")
    p.add_argument("--budget-chars", type=int, help="set the estimated budget directly in characters")
    p.add_argument("--context-tokens", type=int, default=200000, help="context window size (default 200000)")
    p.add_argument("--budget-percent", type=float, default=1.0, help="listing budget as %% of context (default 1)")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    budget = a.budget_chars or int(a.context_tokens * CHARS_PER_TOKEN * a.budget_percent / 100.0)

    def load(roots):
        out = []
        for root in roots:
            files = [root] if os.path.isfile(root) else sorted(find_skills(root))
            out.extend(measure(f) for f in files)
        return out

    skills, plugin_skills = load(a.paths), load(a.plugins)
    r = analyze(skills, budget, plugin_skills)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print("%d skills (+%d plugin skills you cannot edit, %d chars), %d chars listed (~%d tokens)" % (
            r["skills"], r["plugin_skills"], r["plugin_chars"], r["total_chars"], r["total_tokens_est"]))
        print("estimated budget %d chars (~%d tokens), %s%% used. Budget is an estimate from observed behavior, not a documented number." % (
            budget, tokens(budget), r["used_percent"]))
        for n, m in r["findings"]:
            print("  %s: %s" % (n, m))
        if r["heaviest"]:
            print("heaviest of your skills (trim these first):")
            for n, c in r["heaviest"]:
                print("  %5d chars (~%d tokens)  %s" % (c, tokens(c), n))
        if r["over_budget"]:
            print("OVER ESTIMATED BUDGET: some descriptions may be dropped from the listing")
    return 1 if (r["over_budget"] or r["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
