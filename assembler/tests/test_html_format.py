"""What the assembly adds to the format of the site (outputs._html_format)."""

import unittest

from assembler.license import License
from assembler.outputs import _html_format

LICENSE = License("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/")


class TestHtmlFormat(unittest.TestCase):
    def test_nothing_to_add(self):
        self.assertEqual(_html_format(None, False), "")

    def test_the_colours_of_lean_only_with_lean(self):
        self.assertNotIn("lean4.xml", _html_format(LICENSE, False))
        self.assertEqual(_html_format(None, True), "format:\n  html:\n    syntax-definitions:\n"
                                                   "      - engine/assets/lean4.xml\n")

    def test_both_under_one_format(self):
        both = _html_format(LICENSE, True)
        self.assertEqual(both.count("format:"), 1)
        self.assertIn("include-in-header:", both)
        self.assertIn("lean4.xml", both)


if __name__ == "__main__":
    unittest.main()
