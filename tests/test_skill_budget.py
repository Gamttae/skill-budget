import io, json, os, sys, tempfile, unittest
from argparse import Namespace
from contextlib import redirect_stdout, redirect_stderr
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import skill_budget as sb


def write(root, name, desc, extra="", body="body text here\n"):
    d = os.path.join(root, name)
    os.makedirs(d)
    head = "---\nname: %s\n" % name + ("description: %s\n" % desc if desc is not None else "")
    with open(os.path.join(d, "SKILL.md"), "w") as f:
        f.write(head + extra + "---\n" + body)
    return os.path.join(d, "SKILL.md")


def run_main(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = sb.main(argv)
    return code, out.getvalue(), err.getvalue()


class T(unittest.TestCase):
    def test_parse_folded_literal_and_quotes(self):
        fm, _ = sb.parse_frontmatter("---\nname: a\ndescription: >\n  one\n  two\n---\nb")
        self.assertEqual(fm["description"], "one two")
        fm, _ = sb.parse_frontmatter("---\nname: a\ndescription: |\n  one\n  two\n---\nb")
        self.assertEqual(fm["description"], "one\ntwo")
        fm, _ = sb.parse_frontmatter("---\nname: a\ndescription: \"say 'hi'\"\n---\nb")
        self.assertEqual(fm["description"], "say 'hi'")

    def test_no_frontmatter_and_crlf(self):
        self.assertEqual(sb.parse_frontmatter("hello")[0], {})
        fm, _ = sb.parse_frontmatter("---\r\nname: a\r\ndescription: x\r\n---\r\nb")
        self.assertEqual(fm["description"], "x")

    def test_measure_counts_when_to_use(self):
        with tempfile.TemporaryDirectory() as d:
            m = sb.measure(write(d, "a", "x" * 100, "when_to_use: " + "y" * 50 + "\n"))
            self.assertEqual(m["description_chars"], 100)
            self.assertEqual(m["listing_chars"], 151)

    def test_listing_cap_applies_to_description_plus_when(self):
        with tempfile.TemporaryDirectory() as d:
            m = sb.measure(write(d, "a", "x" * 1000, "when_to_use: " + "y" * 700 + "\n"))
            self.assertEqual(m["listing_chars"], 1701)
            self.assertEqual(m["listed_chars"], sb.LISTING_CAP + 1 + 2)
            r = sb.analyze([m], 10**6)
            self.assertTrue(any("DOCUMENTED" in x for _, x in r["findings"]))
            self.assertFalse(any("SPEC" in x for _, x in r["findings"]))

    def test_spec_cap_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            ok = sb.measure(write(d, "ok", "x" * 1024))
            big = sb.measure(write(d, "big", "x" * 1025))
            self.assertFalse(any("SPEC" in x for _, x in sb.analyze([ok], 10**6)["findings"]))
            self.assertTrue(any("SPEC" in x for _, x in sb.analyze([big], 10**6)["findings"]))

    def test_no_description_uses_first_body_line(self):
        with tempfile.TemporaryDirectory() as d:
            m = sb.measure(write(d, "a", None, body="\n\nFirst real line.\nsecond\n"))
            self.assertTrue(m["fallback"])
            self.assertEqual(m["description_chars"], len("First real line."))
            msgs = [x for _, x in sb.analyze([m], 10**6)["findings"]]
            self.assertTrue(any("first body line" in x for x in msgs))

    def test_no_description_empty_body(self):
        with tempfile.TemporaryDirectory() as d:
            m = sb.measure(write(d, "a", None, body=""))
            msgs = [x for _, x in sb.analyze([m], 10**6)["findings"]]
            self.assertTrue(any("empty body" in x for x in msgs))

    def test_plugin_skills_counted_not_ranked(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as q:
            mine = [sb.measure(write(d, "mine", "x" * 100))]
            plug = [sb.measure(write(q, "plug", "y" * 900))]
            r = sb.analyze(mine, 10**6, plug)
            self.assertEqual(r["plugin_skills"], 1)
            self.assertEqual([n for n, _ in r["heaviest"]], ["mine"])
            self.assertEqual(r["total_chars"], mine[0]["listed_chars"] + plug[0]["listed_chars"])

    def test_plugins_flag_through_main(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as q:
            write(d, "mine", "Use when testing the budget tool.")
            write(q, "plug", "y" * 900)
            code, out, _ = run_main([d, "--plugins", q, "--json", "--budget-chars", "100000"])
            data = json.loads(out)
            self.assertEqual(data["plugin_skills"], 1)
            self.assertEqual(code, 0)

    def test_shorten_paths_and_json_sources(self):
        self.assertEqual(sb.shorten_paths(["a", "b"]), "a, b")
        self.assertEqual(sb.shorten_paths(["a", "b", "c", "d"]), "a, b and 2 more")
        with tempfile.TemporaryDirectory() as d:
            write(d, "mine", "Use when testing the budget tool.")
            _, out, _ = run_main([d, "--json", "--budget-chars", "100000"])
            self.assertEqual(json.loads(out)["sources"], [d])

    def test_token_estimate(self):
        self.assertEqual(sb.tokens(400), 100)
        self.assertEqual(sb.tokens(401), 101)

    def test_budget_resolution_order(self):
        ns = lambda **k: Namespace(**dict(dict(budget_chars=None, budget_percent=None, context_tokens=200000), **k))
        self.assertEqual(sb.resolve_budget(ns(), {}, None)[0], 8000)
        self.assertEqual(sb.resolve_budget(ns(context_tokens=1000000), {}, None)[0], 40000)
        self.assertEqual(sb.resolve_budget(ns(), {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "12345"}, None)[0], 12345)
        self.assertEqual(sb.resolve_budget(ns(), {}, 0.02)[0], 16000)
        self.assertEqual(sb.resolve_budget(ns(budget_chars=5), {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "9"}, 0.02)[0], 5)
        self.assertEqual(sb.resolve_budget(ns(), {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "abc"}, None)[0], 8000)

    def test_main_exit_codes_and_json_shape(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "ok", "Use when testing budget things.")
            self.assertEqual(run_main([d, "--budget-chars", "100000"])[0], 0)
            code, out, _ = run_main([d, "--budget-chars", "10", "--json"])
            self.assertEqual(code, 1)
            keys = set(json.loads(out))
            for k in ("skills", "plugin_skills", "total_chars", "total_tokens_est", "budget_chars", "over_budget", "findings", "heaviest", "budget_source"):
                self.assertIn(k, keys)

    def test_nonexistent_path_exit_2(self):
        code, _, err = run_main(["/no/such/path"])
        self.assertEqual(code, 2)
        self.assertIn("no such file", err)

    def test_find_skills_skips_hidden_and_node_modules(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("b", "a", ".git", "node_modules"):
                write(d, n, "Use when testing the budget tool.")
            names = [os.path.basename(os.path.dirname(p)) for p in sb.find_skills(d)]
            self.assertEqual(names, ["a", "b"])


if __name__ == "__main__":
    unittest.main()
