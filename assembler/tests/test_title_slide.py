"""Tests de la déclaration du partial de la page de titre des transparents (issue #69)."""

import unittest

from assembler.outputs import with_title_partial
from assembler.tree import AssemblyError

YAML = "format:\n  revealjs:\n    theme: [default]\n"


class TestPartialDeclare(unittest.TestCase):
    def test_le_partial_sous_revealjs(self):
        self.assertEqual(with_title_partial(YAML),
                         "format:\n  revealjs:\n    template-partials:\n"
                         "      - generated/title-slide.html\n    theme: [default]\n")

    def test_un_format_sans_revealjs_est_refuse(self):
        # sans ce refus, le remplacement ne faisait rien et les logos disparaissaient
        # sans un mot
        with self.assertRaisesRegex(AssemblyError, "revealjs"):
            with_title_partial("format:\n  revealjs: default\n")


if __name__ == "__main__":
    unittest.main()
