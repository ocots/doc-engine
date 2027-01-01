"""The page of activities, generated from content/activities.toml."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj

from assembler.activities import (
    ActivityError,
    load,
    markdown,
    not_placed,
    numbering,
    redirects,
    unknown,
)
from assembler.lang import words

ONE = '''
[[activity]]
name = "game"
about = "def:b"
type = "play"
minutes = 10
title.fr = "Le jeu"
summary.fr = "On joue."
'''
TWO = ONE + '''
[[activity]]
name = "lab"
about = "def:a"
type = "manipulate"
minutes = 5
title = { fr = "L’atelier", en = "The lab" }
summary = { fr = "On règle.", en = "Try it." }
'''


def tree():
    files = [("1.qmd", "chap-1.html", "section", "1", "Suites"),
             ("2.qmd", "chap-2.html", "section", "2", "Séries"),
             # the chapters of the supplement are in one PDF: they have the same page
             ("a.qmd", "complements.pdf", "supplement", "A", "Rappels"),
             ("b.qmd", "complements.pdf", "supplement", "B", "Preuves"),
             ("td1.qmd", "td-1.html", "td", "1", "Calculs"),
             ("tp1.qmd", "tp-1-julia.html", "tp", "1", "Mesures")]
    page = {file: page for file, page, *_ in files}
    where = {"def:a": "1.qmd", "def:b": "1.qmd", "def:c": "2.qmd", "lem:b": "b.qmd",
             "sec:td": "td1.qmd", "exo:tp": "tp1.qmd"}
    return Obj(entries={k: Obj(page=page[file], file=file) for k, file in where.items()},
               files=[{"file": file, "page": page, "kind": kind, "number": number, "title": title}
                      for file, page, kind, number, title in files])


class TestActivities(unittest.TestCase):
    def course(self, text: str | None, files=("game", "lab")) -> Path:
        folder = tempfile.TemporaryDirectory(prefix="ocots-activities-")
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "content").mkdir()
        (root / "render/activites").mkdir(parents=True)
        for name in files:
            for suffix in ("html", "svg"):
                (root / f"render/activites/{name}.{suffix}").touch()
        if text is not None:
            (root / "content/activities.toml").write_text(text)
        return root

    def page(self, activities, language="fr"):
        w = words(language)
        return markdown(activities, tree(), w["names"], w["strings"], "chapter")

    def test_no_file_no_page(self):
        activities = load(self.course(None), "fr")
        self.assertEqual(activities, [])
        self.assertEqual(self.page(activities), "")

    def test_by_chapter_in_the_order_of_the_statements(self):
        text = self.page(load(self.course(TWO), "fr"))
        self.assertIn("## Chapitre 1. Suites {.unnumbered .activites-grille}", text)
        self.assertNotIn("Séries", text)  # a chapter without an activity has no section
        self.assertLess(text.index("L’atelier"), text.index("Le jeu"))
        self.assertIn("### [Le jeu](activites/game.html)", text)
        self.assertNotIn(":::", text)  # a heading in a div is not in the table of contents
        self.assertIn("**Jouer** · 10 min · @def:b", text)

    def headings(self, about, language="fr", division="chapter"):
        text = (ONE + 'title.en = "The game"\nsummary.en = "Play."\n').replace("def:b", about)
        w = words(language)
        page = markdown(load(self.course(text), language), tree(), w["names"], w["strings"],
                        division)
        return [line.removeprefix("## ").split(" {")[0] for line in page.splitlines()
                if line.startswith("## ")]

    def test_a_file_is_named_by_what_it_is(self):
        for about, language, division, heading in [
            ("def:b", "fr", "chapter", "Chapitre 1. Suites"),
            ("def:b", "fr", "section", "Section 1. Suites"),
            ("exo:tp", "fr", "chapter", "TP 1. Mesures"),
            ("exo:tp", "fr", "section", "TP 1. Mesures"),
            ("exo:tp", "en", "chapter", "Practical 1. Mesures"),
            ("sec:td", "fr", "chapter", "TD 1. Calculs"),
            ("sec:td", "en", "chapter", "Tutorial 1. Calculs"),
        ]:
            with self.subTest(about, language=language, division=division):
                self.assertEqual(self.headings(about, language, division), [heading])

    def test_only_under_its_own_chapter_of_the_supplement(self):
        self.assertEqual(self.headings("lem:b"), ["Chapitre B. Preuves"])

    def test_only_what_is_written_in_the_language(self):
        self.assertEqual([a["title"] for a in load(self.course(TWO), "en")], ["The lab"])
        self.assertEqual(self.page(load(self.course(ONE), "en"), "en"), "")

    def test_the_image_of_a_card_is_decorative(self):
        text = self.page(load(self.course(ONE), "fr"))
        self.assertIn('![](activites/game.svg){.activite-vignette .nolightbox alt=""}', text)

    def test_a_language_without_activities_has_no_page_to_link_to(self):
        import assemble
        meta = {"language": "fr", "original-language": "fr", "translations": ["en"]}
        one, = assemble.alternates(meta, self.course(ONE))
        self.assertEqual((one["prefix"], one["missing"]), ("en/", ["activites.html"]))
        two, = assemble.alternates(meta, self.course(TWO))
        self.assertNotIn("missing", two)

    def test_refused(self):
        for bad, message in [
            (ONE.replace('"play"', '"dance"'), "type"),
            (ONE.replace("10", "0"), "minutes"),
            (ONE.replace('summary.fr = "On joue."', ""), "same languages"),
            (ONE.replace('about = "def:b"', ""), "about"),
            (ONE + ONE, "twice"),
            (ONE.replace("[[activity]]", "[[activity"), "invalid TOML"),
        ]:
            with self.subTest(message), self.assertRaisesRegex(ActivityError, message):
                load(self.course(bad), "fr")

    def test_a_missing_page_is_refused(self):
        with self.assertRaisesRegex(ActivityError, "no file render/activites/game.html"):
            load(self.course(ONE, files=()), "fr")

    def test_the_short_address_is_the_one_printed(self):
        root = self.course(ONE + 'short = "play-it"\n')
        meta = {"site": "https://example.org/c/", "language": "fr"}
        one, = numbering(load(root, "fr"), tree(), meta)
        self.assertEqual(one["url"], "https://example.org/c/a/play-it")
        self.assertEqual(one["page"], "activites/game.html")
        plain, = numbering(load(self.course(ONE), "fr"), tree(), meta)
        self.assertEqual(plain["url"], "https://example.org/c/activites/game.html")

    def test_the_redirect_pages(self):
        root = self.course(ONE + 'short = "play-it"\n')
        render = root / "render"
        own = render / "a/kept/index.html"  # written by hand: never removed
        own.parent.mkdir(parents=True)
        own.write_text("mine")
        self.assertTrue(redirects(load(root, "fr"), render))
        page = render / "a/play-it/index.html"
        self.assertIn('url=../../activites/game.html"', page.read_text())
        self.assertFalse(redirects(load(self.course(ONE), "fr"), render))
        self.assertFalse(page.parent.exists())
        self.assertEqual(own.read_text(), "mine")

    def test_a_short_address_is_refused(self):
        for bad, message in [
            (ONE + 'short = "Play it"\n', "lower-case"),
            (ONE + 'short = "../x"\n', "lower-case"),
            (TWO.replace("minutes = ", 'short = "same"\nminutes = '), "already used"),
        ]:
            with self.subTest(bad), self.assertRaisesRegex(ActivityError, message):
                load(self.course(bad), "fr")

    def test_one_that_no_chapter_places_is_warned_of(self):
        activities = load(self.course(TWO), "fr")
        warnings = not_placed(activities, Obj(activities={"game": "1.qmd"}))
        self.assertEqual(len(warnings), 1)
        self.assertIn('activity lab: placed in no chapter', warnings[0])
        self.assertIn('::: {activity="lab"}', warnings[0])

    def test_unknown_statement(self):
        activities = load(self.course(ONE.replace("def:b", "def:zzz")), "fr")
        self.assertEqual(len(unknown(activities, tree())), 1)
        self.assertEqual(self.page(activities), "")  # left out of the public edition
        self.assertEqual(unknown(load(self.course(TWO), "fr"), tree()), [])


if __name__ == "__main__":
    unittest.main()
