"""The message to the readers (assembler/contribute.py)."""

import unittest
from pathlib import Path
from types import SimpleNamespace

from assembler import contribute
from assembler.contribute import Means


class TestMessage(unittest.TestCase):
    def test_it_links_the_issue_forms_of_the_public_repository(self):
        for language, words in (("en", "Open an issue"), ("fr", "Ouvrez une issue")):
            self.assertIn(f"[{words}](https://github.com/org/work/issues/new/choose)",
                          contribute.message("org/work", language))

    def test_nothing_without_a_public_repository(self):
        self.assertEqual(contribute.message("", "en"), "")
        self.assertEqual(contribute.notice("", "en"), "")
        self.assertEqual(contribute.section("", "en", "en", Means(True, True, True), "L"), "")

    def test_both_languages_have_the_same_words(self):
        self.assertEqual(set(contribute.WORDS["en"]), set(contribute.WORDS["fr"]))


class TestSection(unittest.TestCase):
    def section(self, language="en", **means):
        return contribute.section("org/work", language, "fr", Means(**means), "Formalisation")

    def test_it_claims_only_what_the_work_has(self):
        text = self.section()
        for absent in ("Lean", "counter-models", "practicals", "REPRODUCE"):
            self.assertNotIn(absent, text)
        self.assertIn("written proofs", text)

    def test_with_lean_it_says_what_lean_does_not_check(self):
        text = self.section(lean=True)
        self.assertIn("(formalisation.html)", text)
        self.assertIn("The author does not systematically review this correspondence", text)

    def test_the_page_reproduce_of_its_language(self):
        self.assertIn("blob/HEAD/REPRODUCE.en.md", self.section(code=True))
        self.assertIn("blob/HEAD/REPRODUCE.md", self.section("fr", code=True))

    def test_the_punctuation_of_a_list(self):
        lines = [l for l in self.section("fr", lean=True, code=True).splitlines()
                 if l.startswith("- ")]
        self.assertTrue(all(l.endswith(" ;") for l in lines[:-1]))
        self.assertTrue(lines[-1].endswith("."))


class TestDiscuss(unittest.TestCase):
    META = {"repository": "org/work", "language": "fr", "original-language": "fr"}
    RELEASED = SimpleNamespace(version="1.2.0", after=None)

    def discuss(self, status=RELEASED, **meta):
        return contribute.discuss(self.META | meta, status)

    def test_nothing_without_a_public_repository(self):
        self.assertIsNone(self.discuss(repository=""))

    def test_the_forms_exist(self):
        folder = Path(__file__).resolve().parents[2] / "publication/issues"
        for original in ("fr", "en"):
            forms = self.discuss(**{"original-language": original})["forms"]
            self.assertEqual(set(forms), {"error", "question"})
            for address in forms.values():
                start, name = address.split("?template=")
                self.assertEqual(start, "https://github.com/org/work/issues/new")
                text = (folder / original / name).read_text()
                # the fields that the button fills: the place has one line per statement chosen
                self.assertIn("  - type: input\n    id: version\n", text)
                self.assertIn("  - type: textarea\n    id: place\n", text)

    def test_the_version_in_the_language_of_the_forms(self):
        self.assertEqual(self.discuss()["version"], "1.2.0")
        later = SimpleNamespace(version=None, after="v0.3.0")
        self.assertEqual(self.discuss(later)["version"], "développement, après 0.3.0")
        self.assertEqual(self.discuss(later, language="en")["version"],
                         "développement, après 0.3.0")
        self.assertEqual(self.discuss(None, **{"original-language": "en"})["version"],
                         "development")

    def test_the_address_of_the_pages_of_each_language(self):
        self.assertNotIn("address", self.discuss())
        site = "https://exemple.org/work"
        self.assertEqual(self.discuss(site=site)["address"], site + "/")
        self.assertEqual(self.discuss(site=site + "/", language="en")["address"], site + "/en/")


if __name__ == "__main__":
    unittest.main()
