"""Tests de la sélection des langages de programmation d'un TP."""

import unittest
from pathlib import Path

from assembler import proglang
from assembler.proglang import ProgrammingLanguageError

FIXTURE = Path(__file__).parent / "fixture/proglang"
LANGS = ["julia", "python"]


class TestDeclaredLanguages(unittest.TestCase):
    def test_default_is_julia(self):
        self.assertEqual(proglang.declared(None, "tp/p.qmd"), ["julia"])

    def test_rejects_bad_declarations(self):
        for value, message in (([], "at least one"),
                               (["julia", "julia"], "twice"),
                               (["rust"], "unknown"),
                               ("julia", "a list")):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ProgrammingLanguageError, message):
                    proglang.declared(value, "tp/p.qmd")


class TestSelectSource(unittest.TestCase):
    def test_golden_files(self):
        source = (FIXTURE / "source.qmd").read_text()
        for language in LANGS:
            with self.subTest(language):
                self.assertEqual(proglang.select_source(source, language, LANGS, "source.qmd"),
                                 (FIXTURE / f"expected-{language}.qmd").read_text())

    def test_a_group_must_have_every_declared_language_exactly_once(self):
        source = """:::: {.code}
```{julia}
x = 1
```
::::
"""
        with self.assertRaisesRegex(ProgrammingLanguageError, "missing python"):
            proglang.select_source(source, "julia", LANGS, "tp/p.qmd")
        source = """:::: {.code}
```{julia}
x = 1
```
```{julia}
x = 1
```
```{python}
x = 1
```
::::
"""
        with self.assertRaisesRegex(ProgrammingLanguageError, "julia.*twice"):
            proglang.select_source(source, "julia", LANGS, "tp/p.qmd")

    def test_a_multilanguage_tp_rejects_a_cell_outside_a_group(self):
        source = """```{julia}
x = 1
```
"""
        with self.assertRaisesRegex(ProgrammingLanguageError, "outside a .code group"):
            proglang.select_source(source, "julia", LANGS, "tp/p.qmd")

    def test_a_single_language_tp_keeps_todays_cells(self):
        source = """```{julia}
x = 1
```
"""
        self.assertEqual(proglang.select_source(source, "julia", ["julia"], "tp/p.qmd"), source)

    def test_an_inline_group_must_have_every_declared_language(self):
        source = "La valeur [`missing`{.julia}]{.code}.\n"
        with self.assertRaisesRegex(ProgrammingLanguageError, "inline.*missing python"):
            proglang.select_source(source, "julia", LANGS, "tp/p.qmd")

    def test_an_inline_group_rejects_an_undeclared_language(self):
        source = "La valeur [`missing`{.julia} `None`{.python} `nothing`{.rust}]{.code}.\n"
        with self.assertRaisesRegex(ProgrammingLanguageError, "rust"):
            proglang.select_source(source, "julia", LANGS, "tp/p.qmd")


if __name__ == "__main__":
    unittest.main()
