"""Tests des ressources du site (#120) : les notations, la bibliographie et l'index des notions."""

import tempfile
import unittest
from pathlib import Path

from assembler.lang import NAMES
from assembler.resources import (
    Mark,
    index_entries,
    index_markdown,
    index_marks,
    markdown_text,
    notations_markdown,
    parse_entry,
    references,
)
from assembler.tree import AssemblyError, build_tree, stringify
from assembler.views import Decision

CHAPTER = """# Chapitre {#chap:un}

Un [mot]{.idx} avant toute section.

## Section {#sec:une}

::: {#def:objet}
### Objet
Un [objet]{.idxdef entry="Objet"} et un [autre]{.idx entry="Objet"}.
:::

::: {proof-of="thm:t"}
:::: {variant="short"}
Un [court]{.idx entry="Court"}.
::::
:::: {variant="full"}
Un [complet]{.idx entry="Complet"}.
::::
:::

::: {#thm:t}
Énoncé.
:::

::: {#exo:e}
Question.

:::: answer
Une [réponse]{.idx entry="Reponse@Réponse"}.
::::
:::

Encore un [objet]{.idx entry="Objet"}, puis [@b2000] et [@a1990, p. 3].
"""

BIB = """@book{b2000, author = {Beta, Bob}, title = {Deux}, edition = {2}, year = {2000}}
@book{a1990, author = {Alpha, Ann}, title = {Un}, year = {1990}}
@book{c2010, author = {Gamma, Guy}, title = {Trois}, year = {2010}}
"""


class Course(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "content").mkdir()
        self.write(CHAPTER)
        (self.root / "content/references.bib").write_text(BIB)

    def write(self, text: str) -> None:
        (self.root / "content/un.qmd").write_text(text)

    def tree(self):
        section = {"id": "chap:un", "file": "un.qmd", "status": "published"}
        return build_tree(self.root, {"section": [section]}, "public", NAMES["fr"], "chapter")


class TestIndex(Course):
    def marks(self, **changes) -> dict[str, list[Mark]]:
        """Les marques par entrée ; tous les blocs montrés, sauf ce que dit `changes`."""
        tree = self.tree()
        decisions = {b.label: Decision(variants=list(b.variants)) for b in tree.bricks}
        decisions.update(changes)
        found: dict[str, list[Mark]] = {}
        for m in index_marks(self.root, tree, decisions):
            found.setdefault(m.levels[-1][1], []).append(m)
        return found

    def test_l_ancre_est_le_rang_de_la_marque(self):
        marks = self.marks()
        self.assertEqual(marks["mot"][0].href, "chap-un.html#idx-1")
        self.assertEqual(marks["Objet"][-1].href, "chap-un.html#idx-7")

    def test_a_mark_of_a_statement_leads_to_the_statement(self):
        # the index says "Définition 1.1.1": the link shows its title, not the line of the word
        marks = self.marks()
        self.assertEqual([m.href.split("#")[1] for m in marks["Objet"][:2]], ["def:objet"] * 2)
        # in a proof or a solution, far from the title: the mark itself
        self.assertEqual(marks["Court"][0].href, "chap-un.html#idx-4")
        self.assertEqual(marks["Réponse"][0].href, "chap-un.html#idx-6")

    def test_an_anchor_given_by_the_author_is_kept(self):
        self.write("# Un {#chap:un}\n\n::: {#def:a}\n### A\nUn [mot]{#ici .idxdef}.\n:::\n")
        self.assertEqual(self.marks()["mot"][0].href, "chap-un.html#ici")

    def test_le_lieu(self):
        marks = self.marks()
        self.assertEqual(marks["mot"][0].place, "Chapitre 1")
        self.assertEqual([m.place for m in marks["Objet"]],
                         ["Définition 1.1.1", "Définition 1.1.1", "Section 1.1"])
        self.assertEqual(marks["Court"][0].place, "Théorème 1.1.2")  # la preuve : son énoncé

    def test_ce_que_le_site_ne_montre_pas_n_est_pas_dans_l_index(self):
        # une variante et un corrigé absents : leurs ancres n'existent pas ; les rangs restent
        marks = self.marks(**{"proof:thm:t": Decision(variants=["full"]),
                              "solution:exo:e": Decision(omit=True)})
        self.assertNotIn("Court", marks)
        self.assertNotIn("Réponse", marks)
        self.assertEqual(marks["Complet"][0].href, "chap-un.html#idx-5")

    def test_la_syntaxe_de_makeindex(self):
        self.assertEqual(parse_entry("Limite!unicite@unicité"),
                         (("Limite", "Limite"), ("unicite", "unicité")))
        self.assertEqual(parse_entry('a"!b"@c'), (("a!b@c", "a!b@c"),))

    def test_la_page(self):
        def mark(entry, definition, place):
            return Mark(parse_entry(entry), definition, f"p.html#{place}", place)
        text = index_markdown([mark("Zorn", False, "a"), mark("Écart", False, "b"),
                               mark("Écart", True, "c"), mark("Écart", False, "c"),
                               mark("Écart!type", False, "d"), mark("$\\R$", False, "e")],
                              "Symboles")
        self.assertEqual(text, """## Symboles

- $\\R$, [e](p.html#e)

## E

- Écart, [**c**](p.html#c), [b](p.html#b)
    - type, [d](p.html#d)

## Z

- Zorn, [a](p.html#a)
""")

    def test_les_entrees_pour_la_recherche(self):
        self.write('# Un {#chap:un}\n\nUn [sup]{.idxdef entry="Borne!superieure@supérieure" '
                   'synonyms="supremum, plus petit majorant"}.\n')
        self.assertEqual(index_entries(index_marks(self.root, self.tree(), {})),
                         [{"entry": "Borne, supérieure", "href": "chap-un.html#idx-1",
                           "place": "Chapitre 1", "definition": True,
                           "words": ["supremum", "plus petit majorant", "superieure"]}])

    def test_sans_marque_pas_de_page(self):
        self.assertEqual(index_markdown([], "Symboles"), "")


class TestBibliographie(Course):
    def text(self, refs) -> str:
        return str(refs.document)

    def test_numeros_par_auteur_et_seulement_les_cites(self):
        refs = references(self.root, self.tree(), "fr")
        self.assertEqual(refs.numbers, {"a1990": 1, "b2000": 2})
        self.assertNotIn("Trois", self.text(refs))

    def test_la_langue_du_cours(self):
        self.assertIn("2e", self.text(references(self.root, self.tree(), "fr")))
        self.assertIn("2nd", self.text(references(self.root, self.tree(), "en")))

    def entry(self, fields: str) -> str:
        """The text of the only entry of a bibliography."""
        (self.root / "content/references.bib").write_text(fields)
        self.write("# Un {#chap:un}\n\nVoir [@k].\n")
        entries = references(self.root, self.tree(), "en").document["blocks"][0]["c"][1]
        return stringify(entries[0]["c"][1][0]["c"])

    def test_the_volume_of_a_journal_and_of_a_series(self):
        text = self.entry("@article{k, author = {A, B}, title = {T}, journal = {Nature}, "
                          "volume = {323}, number = {6088}, pages = {533--536}, year = {1986}}")
        self.assertIn("Nature 323 (6088), 1986", text)
        text = self.entry("@book{k, author = {A, B}, title = {T}, series = {Universitext}, "
                          "volume = {5}, publisher = {Springer}, year = {2006}}")
        self.assertIn("Universitext, vol. 5, Springer, 2006", text)

    def test_a_doi_is_short_and_goes_before_the_url(self):
        (self.root / "content/references.bib").write_text(
            "@book{k, author = {A, B}, title = {T}, year = {2006}, "
            "doi = {10.1000/xyz}, url = {https://example.org}}")
        self.write("# Un {#chap:un}\n\nVoir [@k].\n")
        text = self.text(references(self.root, self.tree(), "en"))
        self.assertIn(r"{'t': 'Str', 'c': 'DOI\xa0'}, {'t': 'Link'", text)
        self.assertIn("[{'t': 'Str', 'c': '10.1000/xyz'}], ['https://doi.org/10.1000/xyz', '']", text)
        self.assertNotIn("example.org", text)

    def test_une_cle_inconnue_est_refusee_avec_son_fichier(self):
        self.write("# Un {#chap:un}\n\nVoir [@absent].\n")
        with self.assertRaises(AssemblyError) as e:
            references(self.root, self.tree(), "fr")
        self.assertIn("un.qmd: [@absent] is not in content/references.bib", str(e.exception))

    def test_sans_citation_rien(self):
        self.write("# Un {#chap:un}\n\nVoir @chap:un.\n")
        refs = references(self.root, self.tree(), "fr")
        self.assertEqual((refs.numbers, refs.document), ({}, None))


class TestNotations(unittest.TestCase):
    def test_les_groupes_dans_l_ordre(self):
        text = notations_markdown([
            {"symbol": "\\N", "group": "Ensembles", "description": "entiers"},
            {"symbol": "\\{x | x > 0\\}", "group": "Autres", "description": "avec $|x|$ et a*b"},
            {"symbol": "\\R", "group": "Ensembles", "description": "réels"}], "Intro.")
        self.assertLess(text.index("## Ensembles"), text.index("## Autres"))
        self.assertIn("| $\\N$ | entiers |\n| $\\R$ | réels |", text)
        # une barre verticale finirait la cellule
        self.assertIn("| $\\{x \\vert  x > 0\\}$ | avec $\\vert x\\vert $ et a\\*b |", text)

    def test_texte_en_markdown(self):
        self.assertEqual(markdown_text("a_b $x_1$"), "a\\_b $x_1$")


if __name__ == "__main__":
    unittest.main()
