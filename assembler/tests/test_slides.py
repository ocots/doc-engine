"""Tests of the slides of a chapter written on their own (assembler/slides.py): what they
include, the errors they raise, their translation and the decisions of the view slides.

Run from the repository root: ./build test (they call `quarto pandoc`).
"""

import shutil
import tempfile
import unittest
from pathlib import Path

from assembler import slides
from assembler.lang import NAMES
from assembler.tree import AssemblyError, build_tree
from assembler.views import decide_all, load_view

FIXTURE = Path(__file__).parent / "fixture"
VIEW = load_view(Path(__file__).resolve().parents[2] / "views/slides.toml")


def structure(slides_file):
    return {"section": [{"id": "sec:first", "file": "a/1-first.qmd", "status": "published",
                         "slides": slides_file}]}


class TestGoodSlides(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = build_tree(FIXTURE, structure("s/good.slides.qmd"), "dev", NAMES["en"])
        cls.included, cls.errors = slides.read_slides(FIXTURE, cls.tree)

    def test_no_error(self):
        self.assertEqual(self.errors, [])

    def test_included_bricks_and_proofs_in_order(self):
        self.assertEqual(self.included["s/good.slides.qmd"],
                         {"thm:main": "short", "def:object": None, "rem:aside": None,
                          "prop:next": None})

    def test_the_view_shows_only_what_is_included(self):
        decisions, errors, _ = decide_all(VIEW, self.tree)
        self.assertEqual(errors, [])
        slides.decide(decisions, self.tree, self.included)
        self.assertEqual(decisions["proof:thm:main"].variants, ["short"])
        self.assertFalse(decisions["proof:thm:main"].omit)
        # a remark the view omits (no slide variant) is shown when the slides include it
        self.assertEqual(decisions["rem:aside"].variants, ["full"])
        self.assertTrue(decisions["p:motivation"].omit)

    def test_a_missing_slides_file(self):
        with self.assertRaises(AssemblyError):
            build_tree(FIXTURE, structure("s/none.slides.qmd"), "dev", NAMES["en"])


class TestBadSlides(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = build_tree(FIXTURE, structure("s/bad.slides.qmd"), "dev", NAMES["en"])
        _, errors = slides.read_slides(FIXTURE, tree)
        cls.errors = "\n".join(errors)

    def test_unknown_brick(self):
        self.assertIn("thm:missing is not a brick", self.errors)

    def test_unknown_proof_variant(self):
        self.assertIn("no proof variant idea", self.errors)

    def test_proof_of_a_statement_without_one(self):
        self.assertIn("prop:next has no proof", self.errors)

    def test_included_twice(self):
        self.assertIn("def:object is included twice", self.errors)

    def test_simplifies_a_statement_only(self):
        self.assertIn("simplifies rem:aside", self.errors)

    def test_no_brick_written_in_the_slides(self):
        self.assertIn("thm:written: a brick is written in its chapter", self.errors)

    def test_answer_outside_an_invite(self):
        self.assertIn("an ::: answer outside", self.errors)

    def test_unknown_reference(self):
        self.assertIn("unknown reference thm:nowhere", self.errors)


class TestHeight(unittest.TestCase):
    def test_a_percentage_for_a_figure(self):
        for height in ("10%", "45%", "90%"):
            self.assertEqual(slides._height_errors("s.qmd", "fig:a", height), [], height)

    def test_anything_else_is_refused(self):
        for height in ("9%", "91%", "45", "4.5%", "300px", ""):
            self.assertIn("a whole percentage", slides._height_errors("s.qmd", "fig:a", height)[0])
        self.assertEqual(slides._height_errors("s.qmd", "thm:a", "45%"),
                         ["s.qmd: thm:a: height is for a figure"])

    def test_the_inclusions_are_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(FIXTURE / "content", root / "content")
            file = root / "content/s/good.slides.qmd"
            text = file.read_text()
            file.write_text(text.replace('include="def:object"', 'include="def:object" height="45%"'))
            self.assertNotEqual(file.read_text(), text)
            tree = build_tree(root, structure("s/good.slides.qmd"), "dev", NAMES["en"])
            self.assertEqual(slides.read_slides(root, tree)[1],
                             ["s/good.slides.qmd: def:object: height is for a figure"])


class TestPdf(unittest.TestCase):
    def test_the_page_of_the_slides_in_pdf(self):
        import tempfile

        from assembler.outputs import _slides_document
        with tempfile.TemporaryDirectory() as tmp:
            d = {"name": "transparents-4x3", "view": "slides", "files": ["s/good.slides.qmd"],
                 "aspectratio": "43"}
            _slides_document(Path(tmp), d, {"language": "fr", "year": "2026"}, "Cours", ["A"])
            text = (Path(tmp) / "transparents-4x3.qmd").read_text()
        self.assertIn("template: engine/templates/slides.latex", text)
        self.assertIn("\naspectratio: 43\n", text)
        self.assertIn("ocots-view: slides", text)
        self.assertIn('ocots-files: ["s/good.slides.qmd"]', text)
        self.assertIn("::: ocots-slides-source\n\n{{< include ../content/s/good.slides.qmd >}}",
                      text)


class TestTranslation(unittest.TestCase):
    def test_the_same_inclusions_in_the_same_order(self):
        with self.assertRaises(AssemblyError):
            slides.check_translation(FIXTURE, "s/good.slides.qmd", "s/good.slides.fr.qmd")
        slides.check_translation(FIXTURE, "s/good.slides.qmd", "s/good.slides.qmd")


if __name__ == "__main__":
    unittest.main()


class TestTpPage(unittest.TestCase):
    STRINGS = None

    def f(self, languages=("julia", "python")):
        pages = {x: f"tp-1-{x}.html" for x in languages}
        return {"page": pages[languages[0]], "file": "tp/tp1/tp1.qmd",
                "programming-languages": list(languages), "programming-pages": pages}

    def page(self, language="julia", meta=None, languages=("julia", "python")):
        from assembler.lang import words
        from assembler.outputs import _tp_page
        return _tp_page(self.f(languages), meta or {"language": "fr"}, words("fr")["strings"],
                        language)

    def test_the_links_are_in_the_right_column_only(self):
        yaml, head = self.page(meta={"repository": "o/c", "language": "fr"})
        self.assertNotIn("ocots-tp-links", head)  # no buttons under the title
        self.assertNotIn(".ocots-button", head)
        self.assertNotIn('href: "tp-1-julia.ipynb"', yaml)
        self.assertIn('href: "tp-1-julia.zip"', yaml)
        self.assertIn('labpath=tp/tp-1-julia/tp-1-julia.ipynb"', yaml)
        self.assertIn("colab.research.google.com/github/o/c/blob/main/tp/tp-1-julia/tp-1-julia.ipynb",
                      yaml)
        self.assertIn('other-links-title: "Ce TP ailleurs"', yaml)

    def test_colab_for_python_too(self):
        yaml, _ = self.page("python", {"repository": "o/c", "language": "fr"})
        self.assertIn("colab.research.google.com/github/o/c/blob/main/tp/tp-1-python/tp-1-python.ipynb",
                      yaml)

    def test_without_a_repository_no_binder(self):
        yaml, _ = self.page()
        self.assertNotIn('href: "tp-1-julia.ipynb"', yaml)
        self.assertNotIn("mybinder.org", yaml)
        self.assertNotIn("colab.research.google.com", yaml)

    def test_the_engine_depends_on_the_language(self):
        yaml, _ = self.page("julia")
        self.assertIn("engine: julia", yaml)
        self.assertIn("--project=../content/tp/tp1", yaml)
        yaml, _ = self.page("python")
        self.assertIn("engine: jupyter", yaml)
        self.assertNotIn("--project=", yaml)

    def test_the_title_is_fixed_for_every_engine(self):
        # the Jupyter engine would take the title of the page from a heading of the text
        for language in ("julia", "python"):
            yaml, _ = self.page(language)
            self.assertIn('\ntitle: "TP"\ntitle-block-style: none', yaml)

    def test_the_selector_is_logos_that_select_each_other(self):
        _, head = self.page("julia")
        self.assertIn("::: {.ocots-tp-langs}", head)
        self.assertIn("![](engine/assets/langs/julia.svg){.ocots-proglang-logo alt=\"\"}", head)
        self.assertIn("![](engine/assets/langs/python.svg){.ocots-proglang-logo alt=\"\"}", head)
        self.assertIn("](tp-1-python.html){.ocots-proglang", head)
        # the current language is marked, and is not a link to itself
        self.assertIn('.ocots-proglang-current data-proglang="julia" aria-current="page"', head)
        self.assertIn('data-proglang="python"', head)
        self.assertEqual(head.count(".ocots-proglang-current"), 1)
        self.assertIn('title="Faire ce TP en Python"', head)
        _, head = self.page("python")
        self.assertIn("](tp-1-julia.html){.ocots-proglang", head)
        self.assertIn('title="Faire ce TP en Julia"', head)

    def test_a_single_language_has_no_selector(self):
        _, head = self.page("julia", languages=("julia",))
        self.assertNotIn("ocots-tp-langs", head)

    def test_the_page_of_a_practical_work_hides_the_outputs_but_runs_the_code(self):
        yaml, _ = self.page("python")
        self.assertIn("execute:\n  output: false", yaml)
        self.assertNotIn("eval: false", yaml)
