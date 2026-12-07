import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import skill_budget as sb


def write(root, name, desc, extra=""):
    d = os.path.join(root, name)
    os.makedirs(d)
    with open(os.path.join(d, "SKILL.md"), "w") as f:
        f.write("---\nname: %s\ndescription: %s\n%s---\nbody\n" % (name, desc, extra))
    return os.path.join(d, "SKILL.md")


class T(unittest.TestCase):
    def test_parse_plain_and_folded(self):
        fm = sb.parse_frontmatter("---\nname: a\ndescription: >\n  one\n  two\nwhen_to_use: x\n---\nb")
        self.assertEqual(fm["description"], "one two")
        self.assertEqual(fm["when_to_use"], "x")

    def test_no_frontmatter(self):
        self.assertEqual(sb.parse_frontmatter("hello"), {})

    def test_measure_counts_when_to_use(self):
        with tempfile.TemporaryDirectory() as d:
            p = write(d, "a", "x" * 100, "when_to_use: " + "y" * 50 + "\n")
            m = sb.measure(p)
            self.assertEqual(m["description_chars"], 100)
            self.assertEqual(m["listing_chars"], 151)

    def test_listing_cap_applies_to_total(self):
        with tempfile.TemporaryDirectory() as d:
            m = sb.measure(write(d, "a", "x" * 2000))
            self.assertEqual(m["listed_chars"], sb.LISTING_CAP + 1 + 2)

    def test_findings(self):
        with tempfile.TemporaryDirectory() as d:
            skills = [sb.measure(write(d, "big", "x" * 1700)), sb.measure(write(d, "none", ""))]
            r = sb.analyze(skills, 10**6)
            msgs = " ".join(m for _, m in r["findings"])
            self.assertIn("spec cap", msgs)
            self.assertIn("listing cuts", msgs)
            self.assertIn("no description", msgs)

    def test_over_budget_and_ranking(self):
        with tempfile.TemporaryDirectory() as d:
            skills = [sb.measure(write(d, "s%d" % i, "x" * (100 * (i + 1)))) for i in range(3)]
            r = sb.analyze(skills, 200)
            self.assertTrue(r["over_budget"])
            self.assertEqual(r["heaviest"][0][0], "s2")

    def test_plugin_skills_counted_not_ranked(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as q:
            mine = [sb.measure(write(d, "mine", "x" * 100))]
            plug = [sb.measure(write(q, "plug", "y" * 900))]
            r = sb.analyze(mine, 10**6, plug)
            self.assertEqual(r["plugin_skills"], 1)
            self.assertEqual([n for n, _ in r["heaviest"]], ["mine"])
            self.assertEqual(r["total_chars"], mine[0]["listed_chars"] + plug[0]["listed_chars"])

    def test_token_estimate(self):
        self.assertEqual(sb.tokens(400), 100)
        self.assertEqual(sb.tokens(401), 101)

    def test_budget_chars_option(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "ok", "Use when testing budget things.")
            self.assertEqual(sb.main([d, "--budget-chars", "10"]), 1)
            self.assertEqual(sb.main([d, "--budget-chars", "100000"]), 0)

    def test_within_budget(self):
        with tempfile.TemporaryDirectory() as d:
            r = sb.analyze([sb.measure(write(d, "ok", "Use when testing things."))], 10000)
            self.assertFalse(r["over_budget"])
            self.assertEqual(r["findings"], [])

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "ok", "Use when testing budget things.")
            self.assertEqual(sb.main([d]), 0)
            write(d, "huge", "x" * 3000)
            self.assertEqual(sb.main([d, "--json"]), 1)

    def test_budget_option(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "ok", "Use when testing budget things.")
            self.assertEqual(sb.main([d, "--context-tokens", "100", "--budget-percent", "1"]), 1)


if __name__ == "__main__":
    unittest.main()
