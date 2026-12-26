"""Tests de la page « Comment ce cours est fait » et de la notice du poly
(tools/assembler/assembler/about.py, issue #68).

Les fonctions pures (page_markdown, notice, common_link) sur des valeurs écrites ici ;
le chargement (load) sur un petit cours dans un dossier temporaire, avec de faux
sous-modules — un dépôt git local pour conventions/, un fichier carrier pour template/.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/assembler"))

from assembler.about import (About, Pin, common_link, load, notice,  # noqa: E402
                             page_markdown)


def about(conv=True, tmpl=True, common=True, has_notice=True, repo="org/cours",
          site="https://org.github.io/cours", free="", translations=()):
    return About(Pin("v2.9.0", "v2.9.0") if conv else None,
                 Pin("v1.21.1", "v1.21.1") if tmpl else None,
                 common, has_notice, repo, site, free,
                 common_translations=frozenset(translations))


class TestPageMarkdown(unittest.TestCase):

    def test_les_versions_epinglees_au_tag(self):
        page = page_markdown(about(), "fr")
        self.assertIn("[v2.9.0](https://github.com/ocourses/conventions/tree/v2.9.0)", page)
        self.assertIn("[v1.21.1](https://github.com/ocots/latex-template/tree/v1.21.1)", page)

    def test_un_document_qui_n_est_pas_un_cours(self):
        document = replace(about(), kind="document")
        for language, words in (("fr", "Ce document est écrit"), ("en", "This document is written")):
            self.assertIn(words, page_markdown(document, language))
        self.assertIn("Comment ce document est fait", notice(document, "fr", "fr"))
        self.assertIn("How this document is made", notice(document, "en", "en"))

    def test_le_lien_vers_la_page_commune_au_tag_epingle(self):
        page = page_markdown(about(), "fr")
        self.assertIn("https://github.com/ocourses/conventions/blob/v2.9.0/comment-cest-fait.md",
                      page)

    def test_le_depot_et_le_signalement(self):
        page = page_markdown(about(), "fr")
        self.assertIn("[org/cours](https://github.com/org/cours)", page)
        self.assertIn("[Ouvrez une issue](https://github.com/org/cours/issues/new/choose)", page)
        # regression: the page said that the sources of the text are public (OPN5)
        self.assertNotIn("sources de ce cours sont publiques", page)

    def test_le_texte_libre_du_cours(self):
        self.assertIn("texte libre", page_markdown(about(free="un texte libre"), "fr"))
        self.assertNotIn("texte libre", page_markdown(about(), "fr"))

    def test_la_page_en_anglais(self):
        page = page_markdown(about(), "en")
        self.assertIn("How it is written", page)
        self.assertIn("proofread", page)
        self.assertIn("[Open an issue](https://github.com/org/cours/issues/new/choose)", page)

    def test_la_ponctuation_de_chaque_langue(self):
        # l'espace avant les deux-points est française : pas dans la page anglaise
        self.assertIn("writing conventions: [v2.9.0]", page_markdown(about(), "en"))
        self.assertIn("conventions de rédaction : [v2.9.0]", page_markdown(about(), "fr"))

    def test_sans_epinglage_pas_de_section_des_regles(self):
        page = page_markdown(about(conv=False, tmpl=False), "fr")
        self.assertNotIn("Les règles suivies", page)
        self.assertIn("Comment il est écrit", page)  # le reste de la page tient sans elles

    def test_sans_depot_pas_de_section_depot(self):
        self.assertNotIn("Le dépôt", page_markdown(about(repo=""), "fr"))


class TestLienCommun(unittest.TestCase):

    def test_epingle_avant_la_page_le_lien_est_le_depot(self):
        # un pin plus ancien que comment-cest-fait.md ne peut pas la lier : repli sur le dépôt
        self.assertEqual(common_link(about(common=False), "fr"),
                         "https://github.com/ocourses/conventions")

    def test_un_pin_hors_tag_pointe_le_commit(self):
        a = About(Pin("v2.9.0-3-g1234567", "1234567abcdef"), None, True, False, "", "", "")
        self.assertIn("blob/1234567abcdef/comment-cest-fait.md", common_link(a, "fr"))

    PAGE = "https://github.com/ocourses/conventions/blob/v2.9.0/comment-cest-fait"

    def test_the_page_in_the_language_of_the_site(self):
        a = about(translations=["en"])
        self.assertEqual(common_link(a, "fr"), f"{self.PAGE}.md")
        self.assertEqual(common_link(a, "en"), f"{self.PAGE}.en.md")

    def test_a_translated_page_is_cited_by_its_own_title(self):
        page = page_markdown(about(translations=["en"]), "en")
        self.assertIn(f'["How this course is made"]({self.PAGE}.en.md)', page)
        self.assertNotIn("in French", page)

    def test_without_the_translation_the_french_page_and_a_word_that_says_so(self):
        # regression: the English page cited the French one under an English title
        page = page_markdown(about(), "en")
        self.assertIn(f"[« Comment ce cours est fait »]({self.PAGE}.md) (in French)", page)
        self.assertNotIn("How this course is made", page)

    def test_a_language_without_words_follows_the_english_page(self):
        # the page of the site is then in English (_words): so is the common page
        self.assertEqual(common_link(about(translations=["en"]), "de"), f"{self.PAGE}.en.md")
        self.assertEqual(common_link(about(translations=["en", "de"]), "de"),
                         f"{self.PAGE}.de.md")

    def test_the_french_page_never_says_it_is_in_french(self):
        self.assertNotIn("in French", page_markdown(about(), "fr"))


class TestNotice(unittest.TestCase):

    def test_la_notice_renvoie_a_la_page_du_site(self):
        n = notice(about(), "fr", "fr")
        self.assertIn("<https://org.github.io/cours/apropos.html>", n)
        self.assertIn("agent", n)

    def test_la_notice_dune_traduction_dans_son_dossier(self):
        self.assertIn("<https://org.github.io/cours/en/apropos.html>",
                      notice(about(), "en", "fr"))

    def test_sans_site_le_depot_en_repli(self):
        self.assertIn("https://github.com/org/cours", notice(about(site=""), "fr", "fr"))

    def test_sans_site_ni_depot_pas_de_notice(self):
        self.assertEqual(notice(about(site="", repo=""), "fr", "fr"), "")


class TestLoad(unittest.TestCase):
    """Le chargement : un cours en dossier temporaire, de faux sous-modules."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="ocots-about-"))

    def _sous_module_git(self, name: str, tag: str | None = "v1.0.0"):
        sub = self.root / name
        sub.mkdir(parents=True)
        subprocess.run(["git", "-C", str(sub), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(sub), "commit", "-q", "--allow-empty", "-m", "x"],
                       check=True, env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
                                        "PATH": os.environ.get("PATH", "")})
        if tag:
            subprocess.run(["git", "-C", str(sub), "tag", tag], check=True)

    def test_sans_sous_module_pas_depin_ni_avertissement(self):
        a, warnings = load(self.root, {})
        self.assertIsNone(a.conventions)
        self.assertIsNone(a.template)
        self.assertEqual(warnings, [])

    def test_la_version_lue_dans_le_pointeur(self):
        self._sous_module_git("conventions", "v2.9.0")
        (self.root / "conventions" / "comment-cest-fait.md").write_text("# x")
        a, warnings = load(self.root, {})
        self.assertEqual(a.conventions.display, "v2.9.0")
        self.assertTrue(a.common_page)
        self.assertEqual(a.common_translations, frozenset())
        self.assertEqual(warnings, [])

    def test_the_translations_of_the_common_page_are_read_in_the_pin(self):
        self._sous_module_git("conventions", "v2.9.0")
        for name in ("comment-cest-fait.md", "comment-cest-fait.en.md", "slides.en.md"):
            (self.root / "conventions" / name).write_text("# x")
        a, warnings = load(self.root, {})
        self.assertEqual(a.common_translations, frozenset({"en"}))
        self.assertEqual(warnings, [])

    def test_un_pin_avant_la_page_commune_avertit(self):
        self._sous_module_git("conventions", "v2.9.0")  # pas de comment-cest-fait.md
        _, warnings = load(self.root, {})
        self.assertTrue(any("comment-cest-fait" in w for w in warnings))

    def test_un_template_avant_notice_avertit(self):
        self._sous_module_git("template")
        carrier = self.root / "template/tex/carrier"
        carrier.mkdir(parents=True)
        (carrier / "ocots-carrier-book.sty").write_text("% sans notice\n")
        a, warnings = load(self.root, {})
        self.assertFalse(a.notice_command)
        self.assertTrue(any("notice" in w for w in warnings))

    def _template(self, book: bool, article: bool):
        self._sous_module_git("template")
        carrier = self.root / "template/tex/carrier"
        carrier.mkdir(parents=True)
        for name, known in (("book", book), ("article", article)):
            (carrier / f"ocots-carrier-{name}.sty").write_text(
                "\\newcommand{\\notice}[1]{}\n" if known else "% sans notice\n")

    def test_un_template_avec_notice_ne_rien_dit(self):
        self._template(book=True, article=True)
        a, warnings = load(self.root, {})
        self.assertTrue(a.notice_command)
        self.assertTrue(a.td_notice)
        self.assertEqual(warnings, [])

    def test_un_template_sans_notice_de_td_avertit(self):
        # latex-template avant la notice des TD (#127) : le lien reste sous le titre
        self._template(book=True, article=False)
        a, warnings = load(self.root, {})
        self.assertTrue(a.notice_command)
        self.assertFalse(a.td_notice)
        self.assertEqual(len(warnings), 1)
        self.assertIn("in the tutorials", warnings[0])

    def tearDown(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
