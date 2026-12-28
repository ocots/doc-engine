"""Tests de la source unique des notations du poly (content/notations.toml)."""

import tempfile
import unittest
from pathlib import Path

from assembler.notations import NotationError, latex, load

VALID = r'''
[[notation]]
symbol = "\\N"
group.fr = "Ensembles"
group.en = "Sets"
description.fr = "entiers naturels"
description.en = "natural numbers"

[[notation]]
symbol = "\\R"
group.fr = "Ensembles"
group.en = "Sets"
description.fr = "nombres réels"
description.en = "real numbers"

[[notation]]
symbol = "(u_n)_{n \\in \\N}"
group.fr = "Suites"
group.en = "Sequences"
description.fr = "suite réelle, à 5 % près dans cet exemple"
description.en = "real sequence, within 5 % in this example"

[[notation]]
symbol = "\\abs{x}"
group.fr = "Suites"
group.en = "Sequences"
description.fr = "valeur absolue de $x$"
description.en = "absolute value of $x$"
'''


def write(test: unittest.TestCase, text: str) -> Path:
    """`text` dans un notations.toml d'un dossier temporaire, effacé après le test."""
    folder = tempfile.TemporaryDirectory(prefix="ocots-notations-")
    test.addCleanup(folder.cleanup)
    path = Path(folder.name) / "notations.toml"
    path.write_text(text)
    return path


class TestLoad(unittest.TestCase):
    def write(self, text: str) -> Path:
        return write(self, text)

    def test_lecture_ordonee_et_traduite(self):
        entries = load(self.write(VALID), "fr")
        self.assertEqual([e["symbol"] for e in entries], ["\\N", "\\R", "(u_n)_{n \\in \\N}", "\\abs{x}"])
        self.assertEqual([e["group"] for e in entries], ["Ensembles", "Ensembles", "Suites", "Suites"])
        self.assertEqual(entries[0]["description"], "entiers naturels")

    def test_une_autre_langue(self):
        entries = load(self.write(VALID), "en")
        self.assertEqual(entries[0]["group"], "Sets")
        self.assertEqual(entries[0]["description"], "natural numbers")

    def test_symbole_obligatoire(self):
        text = VALID.replace('symbol = "\\\\N"\n', "", 1)
        with self.assertRaisesRegex(NotationError, "entrée 1.*symbol"):
            load(self.write(text), "fr")

    def test_description_de_la_langue_obligatoire(self):
        text = VALID.replace('description.fr = "entiers naturels"\n', "", 1)
        with self.assertRaisesRegex(NotationError, "entrée 1.*description.*fr"):
            load(self.write(text), "fr")

    def test_description_avec_des_dollars_equilibres(self):
        text = VALID.replace('description.fr = "valeur absolue de $x$"',
                             'description.fr = "valeur absolue de $x"')
        with self.assertRaisesRegex(NotationError, "entrée 4.*\\$"):
            load(self.write(text), "fr")


class TestLatex(unittest.TestCase):
    def test_page_groupes_et_lignes(self):
        entries = load(write(self, VALID), "fr")
        out = latex(entries, "Notations")
        self.assertIn("\\chapter*{Notations}%", out)
        self.assertIn("\\addcontentsline{toc}{chapter}{Notations}%", out)
        self.assertLess(out.index("\\paragraph*{Ensembles.}"), out.index("\\paragraph*{Suites.}"))
        self.assertIn("\\notarow{\\N}{entiers naturels}", out)
        self.assertIn("à 5 \\% près", out)
        self.assertIn("valeur absolue de $x$", out)
        self.assertIn("\\begin{longtable}{N}", out)
        self.assertIn("\\notamesure{(u_n)_{n \\in \\N}}", out)
        self.assertNotIn("\\settowidth{\\notagauche}{$", out)

    def test_the_layout_of_its_tables_stays_on_the_page(self):
        # \LTleft and the others moved every table of the PDF to the right
        out = latex(load(write(self, VALID), "fr"), "Notations")
        group = out[out.index("\\begingroup"):out.index("\\endgroup")]
        for setting in ("\\LTleft", "\\LTright", "\\LTpre", "\\LTpost", "\\arraystretch"):
            self.assertEqual(out.count(setting), group.count(setting), setting)
            self.assertIn(setting, group)
        self.assertEqual(out.count("\\begin{longtable}"), group.count("\\begin{longtable}"))


if __name__ == "__main__":
    unittest.main()
