"""An activity placed in a chapter: its card on the site, a footnote in the PDF, a note on the
slide of its statement."""

import json
import shutil
import unittest
from pathlib import Path

from tests.test_filtre import assemble, assemble_run, assembly_dir
from tests.test_filtre import render as render_page

DECLARED = """[[activity]]
name = "atelier"
about = "thm:principal"
type = "manipulate"
minutes = 5
title.fr = "L’atelier & co"
summary.fr = "On règle."
"""
BLOCK = '::: {activity="atelier"}\nOn peut essayer.\n:::\n\n'
AFTER = "La @fig:essai montre"
URL = "https://exemple.org/cours/activites/atelier.html"


def render(*args: str) -> str:
    """A page, without the line breaks that pandoc puts between the words."""
    return " ".join(render_page(*args).split())


def course(content: Path, block: str = BLOCK, declared: str = DECLARED, site: bool = True,
           before: str = AFTER) -> None:
    (content / "activities.toml").write_text(declared)
    (content.parent / "render/activites").mkdir(parents=True)
    for suffix in ("html", "svg"):
        (content.parent / f"render/activites/atelier.{suffix}").touch()
    chapter = content / "1-chap/chap.qmd"
    text = chapter.read_text()
    assert text.count(before) == 1
    chapter.write_text(text.replace(before, block + before))
    if site:
        metadata = content / "metadata.toml"
        metadata.write_text('site = "https://exemple.org/cours/"\n' + metadata.read_text())


class TestActivities(unittest.TestCase):
    def assembled(self, **options) -> Path:
        root = assemble("public", lambda content: course(content, **options))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        return root

    def refused(self, message: str, **options) -> None:
        r, root = assemble_run("public", lambda content: course(content, **options))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn(message, r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_the_site_has_the_sentence_and_the_card(self):
        page = render(self.assembled(), "chap-un.qmd", "html")
        self.assertIn('<div id="activite-atelier" class="activite-bloc"', page)
        self.assertIn("On peut essayer.", page)
        self.assertIn('href="activites/atelier.html"', page)
        self.assertIn("<b>Manipuler</b> · 5 min", page)
        self.assertIn("L’atelier &amp; co", page)

    def test_the_pdf_has_a_footnote_at_the_end_of_the_paragraph_before(self):
        tex = render(self.assembled(), "poly.qmd", "latex")
        self.assertRegex(tex, r"Une phrase avant l'exercice\.\\footnote\{À faire sur le site : "
                              r"L'atelier \\& co\.\\\\ \\href\{" + URL + r"\}"
                              r"\{\\nolinkurl\{exemple\.org/cours/activites/atelier\.html\}\}\}")
        self.assertNotIn("On peut essayer", tex)
        self.assertNotIn("activite-corps", tex)

    def test_a_title_that_ends_with_a_question_mark_has_no_full_stop(self):
        root = self.assembled(declared=DECLARED.replace("L’atelier & co", "Jusqu’où ?"))
        self.assertRegex(render(root, "poly.qmd", "latex"), r"Jusqu'où \?\\\\ \\href")

    def test_two_activities_after_one_paragraph_share_a_footnote(self):
        # regression: two footnotes side by side, whose marks 2 and 3 read as 23
        second = DECLARED.replace('"atelier"', '"essai"').replace("L’atelier & co", "Un essai")

        def change(content):
            course(content, block=BLOCK + BLOCK.replace("atelier", "essai"),
                   declared=DECLARED + "\n" + second)
            for suffix in ("html", "svg"):
                (content.parent / f"render/activites/essai.{suffix}").touch()
        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        tex = render(root, "poly.qmd", "latex")
        self.assertEqual(tex.count("\\footnote{"), 1)
        note = tex[tex.index("\\footnote{"):]
        self.assertLess(note.index("L'atelier"), note.index("Un essai"))
        self.assertIn("activites/essai.html", note)

    def test_a_greek_letter_of_a_title_is_a_formula_in_the_pdf(self):
        root = self.assembled(declared=DECLARED.replace("L’atelier & co", "Atelier ε–N"))
        for page in ("poly.qmd", "slides.qmd"):  # pdflatex stops on a bare ε
            tex = render(root, page, "latex")
            self.assertIn(r"Atelier \(\varepsilon\)--N", tex)
            self.assertNotIn("ε", tex)
        self.assertIn("Atelier ε–N", render(root, "chap-un.qmd", "html"))

    def test_no_paragraph_before_a_sentence(self):
        # just after a heading, there is no paragraph to carry the note
        tex = render(self.assembled(before="Une phrase avant la définition."), "poly.qmd", "latex")
        self.assertNotIn("\\footnote", tex)
        self.assertRegex(tex, r"À faire sur le site : L'atelier")

    def test_without_a_published_site_the_note_has_no_address(self):
        root = self.assembled(site=False)
        self.assertRegex(render(root, "poly.qmd", "latex"), r"L'atelier \\& co\.\}")
        data = json.loads((assembly_dir(root) / "numbering.json").read_text())
        self.assertNotIn("url", data["activities"][0])

    def test_the_slides_have_one_note_on_the_slide_of_the_statement(self):
        root = self.assembled()
        html = render(root, "slides.qmd", "revealjs")
        self.assertEqual(html.count("ocots-activities"), 1)
        slide = html[html.index("Le théorème principal tient"):html.index("Un segment")]
        self.assertIn("ocots-activities", slide)
        self.assertIn('href="activites/atelier.html"', slide)
        tex = render(root, "slides.qmd", "latex")
        self.assertEqual(tex.count(URL), 1)
        # on the line above the title: a footnote falls off a full slide
        self.assertRegex(tex, r"\\begin\{slide\}\{[^\n]*\\href\{" + URL + r"\}[^\n]*\{Le théorème")

    def test_the_link_to_a_language_without_this_page_leads_to_its_home(self):
        root = self.assembled()
        path = assembly_dir(root) / "numbering.json"
        data = json.loads(path.read_text())
        data["lang"]["alternates"] = [{"language": "en", "name": "English", "prefix": "en/",
                                       "missing": ["activites.html"]}]
        path.write_text(json.dumps(data))
        macros = "ocots-macros=../content/macros.tex"
        self.assertIn('href="en/index.html" hreflang="en"', render(root, "activites.qmd", "html", macros))
        self.assertIn('href="en/chap-un.html" hreflang="en"', render(root, "chap-un.qmd", "html", macros))

    def test_a_course_without_activities_is_unchanged(self):
        root = assemble("public")
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        data = json.loads((assembly_dir(root) / "numbering.json").read_text())
        self.assertNotIn("activities", data)

    def test_refused(self):
        self.refused("not in content/activities.toml", block=BLOCK.replace("atelier", "autre"))
        self.refused("placed twice", block=BLOCK + BLOCK)
        self.refused("a sentence must bring it", block='::: {activity="atelier"}\n:::\n\n')
        self.refused("not inside one", block="::: note\n" + BLOCK + ":::\n\n")


if __name__ == "__main__":
    unittest.main()
