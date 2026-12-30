"""The table of contents of the site (assembler/contents.py), on the small course of the tests:
what it lists, and that each of its links leads to a header of the page of its chapter."""

import re
import shutil
import unittest

from tests.test_filtre import assemble, render

CHAPTER = """# Second chapitre {#chap:deux}

Une phrase d'ouverture.

## Le cas $n = 2$ {#sec:cas}

### Une sous-section

Du texte.

### Avec un label {#ssec:label}

Du texte.

## Sans label

Du texte.
"""
STRUCTURE = """
[[part]]
id = "part:une"
file = "partie.qmd"
status = "published"

[[part.section]]
id = "chap:deux"
file = "deux.qmd"
status = "published"

[[part.section]]
id = "chap:brouillon"
file = "brouillon.qmd"
status = "draft"

[[supplement]]
id = "chap:annexe"
file = "annexe.qmd"
status = "published"
"""


def change(content):
    (content / "partie.qmd").write_text("# Une partie {#part:une}\n\nSon texte.\n")
    (content / "deux.qmd").write_text(CHAPTER)
    (content / "brouillon.qmd").write_text("# Un brouillon {#chap:brouillon}\n\nTexte.\n")
    (content / "annexe.qmd").write_text("# Une annexe {#chap:annexe}\n\n## Sa section\n\nTexte.\n")
    path = content / "structure.toml"
    path.write_text(path.read_text() + STRUCTURE)


class TestContents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = assemble("public", change)
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)
        cls.page = (cls.root / "render/sommaire.qmd").read_text()
        cls.html = render(cls.root, "sommaire.qmd", "html")

    def test_parts_chapters_and_sections(self):
        lines = [x for x in self.page.splitlines() if "](" in x]
        self.assertEqual(lines, [
            "## [Chapitre 1. Un chapitre](chap-un.html) {.unnumbered}",
            '<li class="ms-3">[1.1 Une section](chap-un.html#sec:une)</li>',
            "## [Partie I. Une partie](part-une.html) {.unnumbered}",
            "### [Chapitre 2. Second chapitre](chap-deux.html) {.unnumbered}",
            '<li><details class="ocots-fold"><summary>[2.1 Le cas $n = 2$](chap-deux.html#sec:cas)'
            "</summary>",
            "<li>[Une sous-section](chap-deux.html#une-sous-section)</li>",
            "<li>[Avec un label](chap-deux.html#ssec:label)</li>",
            '<li class="ms-3">[2.2 Sans label](chap-deux.html#sans-label)</li>',
        ])

    def test_neither_a_draft_nor_the_supplement(self):
        self.assertNotIn("brouillon", self.page)
        self.assertNotIn("annexe", self.page)

    def test_every_link_leads_to_a_header(self):
        links = re.findall(r'href="(chap-\w+)\.html#([^"]+)"', self.html)
        self.assertEqual(len(links), 5)
        for page, anchor in links:
            self.assertIn(f'id="{anchor}"', render(self.root, f"{page}.qmd", "html"))

    def test_the_subsections_are_folded(self):
        self.assertRegex(self.html, r'(?s)<details class="ocots-fold">\s*<summary>.*?sec:cas.*?'
                                    r"</summary>.*?une-sous-section.*?</details>")
        self.assertEqual(self.html.count("<details"), self.html.count("</details>"))
        self.assertNotIn("<details open", self.html)

    def test_it_is_not_in_the_search(self):
        self.assertIn("search: false", self.page)


if __name__ == "__main__":
    unittest.main()
