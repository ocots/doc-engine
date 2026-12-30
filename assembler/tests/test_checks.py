"""Tests of what the checks record (assembler/checks.py), and of the place of a warning."""

import tempfile
import unittest
from pathlib import Path

from assembler import checks, conventions
from assembler.lang import NAMES
from assembler.tree import Warning_, build_tree


def by_name(results: checks.Results) -> dict[str, dict]:
    return {c["name"]: c for c in results.as_json()}


class TestResults(unittest.TestCase):
    def setUp(self):
        self.results = checks.Results()

    def test_every_check_is_given_even_when_it_did_not_run(self):
        self.results.ran("index")
        out = self.results.as_json()
        self.assertEqual([c["name"] for c in out], list(checks.CHECKS))
        found = by_name(self.results)
        self.assertEqual(found["index"], {"name": "index", "rule": None, "status": "ran",
                                          "findings": []})
        self.assertEqual((found["views"]["status"], found["views"]["reason"]),
                         ("skipped", checks.STOPPED))

    def test_a_check_out_of_the_list_is_refused(self):
        with self.assertRaisesRegex(KeyError, "indexx"):
            self.results.ran("indexx", ["a warning"])

    def test_the_place_of_a_finding(self):
        self.results.ran("index", [Warning_("text", file="content/a.md", label="def:a"), "plain"])
        self.assertEqual(by_name(self.results)["index"]["findings"], [
            {"level": "warning", "label": "def:a", "file": "content/a.md", "message": "text"},
            {"level": "warning", "message": "plain"}])

    def language(self, code, **checked):
        one = checks.Results()
        for name, errors in checked.items():
            one.ran(name, errors=errors)
        self.results.add(code, one.checks)

    def test_a_check_skipped_in_one_language_ran_if_it_ran_in_another(self):
        for order in (("en", "fr"), ("fr", "en")):
            self.results = checks.Results()
            for code in order:
                one = checks.Results()
                if code == "en":
                    one.skipped("translations", "no translation")
                else:
                    one.ran("translations", ["w"])
                self.results.add(code, one.checks)
            entry = by_name(self.results)["translations"]
            self.assertEqual(entry["status"], "ran", order)
            self.assertNotIn("reason", entry)
            self.assertEqual(entry["findings"][0]["language"], "fr")

    def test_a_stop_before_the_last_language(self):
        # the text in French was not read: nothing ran in every language
        self.language("en", sources=[], index=[], references=["unknown"])
        self.results.stopped("the assembler stopped", last=False)
        found = by_name(self.results)
        self.assertEqual([found[n]["status"] for n in ("sources", "index", "references")],
                         ["skipped", "skipped", "failed"])

    def test_a_stop_in_the_last_language(self):
        self.language("en", sources=[], index=[], pages=[])
        self.language("fr", sources=[], references=["unknown"])
        self.results.stopped("the assembler stopped", last=True)
        found = by_name(self.results)
        self.assertEqual([found[n]["status"] for n in ("sources", "references", "pages")],
                         ["ran", "failed", "skipped"])

    def test_a_stop_that_no_check_explains(self):
        self.results.stopped("content/macros.tex is missing", last=True)
        entry = by_name(self.results)["sources"]
        self.assertEqual((entry["status"], entry["findings"][0]["message"]),
                         ("failed", "content/macros.tex is missing"))

    def test_an_interruption_is_not_a_failure(self):
        self.language("en", sources=[])
        self.results.stopped(None, last=False)
        self.assertEqual({c["status"] for c in self.results.as_json()}, {"skipped"})


class TestConventions(unittest.TestCase):
    def tree(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "content").mkdir()
        (root / "content/c.qmd").write_text("# C {#chap:c}\n\n" + text)
        return build_tree(root, {"section": [{"id": "chap:c", "file": "c.qmd",
                                              "status": "published"}]}, "dev", NAMES["fr"],
                          "chapter")

    def test_the_place_of_a_warning(self):
        said = conventions.check(self.tree("::: {#def:a}\nA.\n:::\n\n::: {#prop:b}\nB.\n:::\n"))
        self.assertEqual([(w.label, w.file) for w in said], [("prop:b", "content/c.qmd")])

    def test_the_exemptions_of_a_rule_with_their_reason(self):
        tree = self.tree("<!-- ocots-lint: ignore P5 — four independent remarks -->\n\nText.\n\n"
                         "<!-- ocots-lint: ignore P2 -->\n\nText.\n")
        self.assertEqual(conventions.exemptions(tree, "P5"),
                         [{"file": "content/c.qmd", "reason": "four independent remarks"}])
        self.assertEqual(conventions.exemptions(tree, "P2"),
                         [{"file": "content/c.qmd", "reason": ""}])


if __name__ == "__main__":
    unittest.main()
