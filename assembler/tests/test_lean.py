"""Tests of the Lean links (assembler/lean.py and the lean attribute of the tree)."""

import tempfile
import unittest
from pathlib import Path

from assembler import lean
from assembler.tree import AssemblyError, build_tree

STATUS = {
    "toolchain": "leanprover/lean4:v4.35.0", "mathlib": "v4.35.0",
    "declarations": {
        "M.good": {"kind": "theorem", "module": "M.A", "file": "lean/M/A.lean", "first": 3,
                   "last": 5, "axioms": ["propext", "Quot.sound"], "code": "theorem good"},
        "M.other": {"kind": "theorem", "module": "M.B", "file": "lean/M/B.lean", "first": 1,
                    "last": 2, "axioms": [], "code": "theorem other"},
    },
}

STATEMENT = """# S {#sec:s}

::: {#thm:a lean="M.good"}
### Title
The statement.

:::: {variant="lean-note"}
The formal statement assumes more.
::::
:::
"""


class TestLean(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.n = 0

    def tearDown(self):
        self._tmpdir.cleanup()

    def build(self, text):
        self.n += 1
        root = Path(self._tmpdir.name) / str(self.n)
        (root / "content").mkdir(parents=True)
        (root / "content/p.qmd").write_text("# P {#part:p}\n")
        (root / "content/s.qmd").write_text(text)
        structure = {"part": [{"id": "part:p", "file": "p.qmd", "status": "published",
                               "section": [{"id": "sec:s", "file": "s.qmd",
                                            "status": "published"}]}]}
        return build_tree(root, structure, "dev")

    def test_a_statement_links_to_its_declarations_with_a_note(self):
        tree = self.build(STATEMENT)
        (brick,) = tree.bricks
        self.assertEqual((brick.lean, brick.lean_note, brick.variants),
                         (["M.good"], True, ["full"]))
        links, errors = lean.link(tree.bricks, STATUS)
        self.assertEqual(errors, [])
        self.assertEqual([d["name"] for d in links["thm:a"]["declarations"]], ["M.good"])
        self.assertTrue(links["thm:a"]["note"])

    def test_the_note_stands_next_to_variants(self):
        text = ("# S {#sec:s}\n\n::: {#thm:a lean=\"M.good\"}\n:::: {variant=\"full\"}\nA.\n"
                "::::\n:::: {variant=\"short\"}\nB.\n::::\n:::: {variant=\"lean-note\"}\nC.\n"
                "::::\n:::\n")
        (brick,) = self.build(text).bricks
        self.assertEqual((brick.variants, brick.lean_note), (["full", "short"], True))

    def test_a_missing_declaration_or_status_is_an_error(self):
        tree = self.build(STATEMENT.replace("M.good", "M.missing"))
        _, errors = lean.link(tree.bricks, STATUS)
        self.assertEqual(errors, ["thm:a: the Lean declaration M.missing does not exist"])
        _, errors = lean.link(tree.bricks, None)
        self.assertIn("run ./build lean", errors[0])

    @staticmethod
    def library_with(**bad):
        """The errors of the library when it has one more declaration, M.bad."""
        good = STATUS["declarations"]["M.good"]
        return lean.check_library({"declarations": {**STATUS["declarations"],
                                                    "M.bad": good | bad}})

    def test_the_axioms_of_the_foundations_are_admitted(self):
        self.assertEqual(lean.check_library(STATUS), [])
        self.assertEqual(self.library_with(axioms=["propext", "Classical.choice", "Quot.sound"]),
                         [])

    def test_a_sorry_is_an_error(self):
        self.assertEqual(self.library_with(axioms=["propext", "sorryAx"]),
                         ["Lean: M.bad (lean/M/A.lean:3) uses sorry"])

    def test_a_theorem_that_uses_another_axiom_is_an_error(self):
        self.assertEqual(self.library_with(axioms=["propext", "M.myAxiom"]),
                         ["Lean: M.bad (lean/M/A.lean:3) depends on the axioms M.myAxiom, "
                          "which are not admitted"])

    def test_a_declared_axiom_is_an_error_even_unused(self):
        (error,) = self.library_with(kind="axiom", axioms=["M.bad"])
        self.assertIn("M.bad (lean/M/A.lean:3) is an axiom", error)
        self.assertIn("hypothesis", error)

    def test_only_statements_link_to_lean(self):
        with self.assertRaisesRegex(AssemblyError, "only a statement"):
            self.build("# S {#sec:s}\n\n::: {#rem:a lean=\"M.good\"}\nR.\n:::\n")
        with self.assertRaisesRegex(AssemblyError, "without lean declarations"):
            self.build(STATEMENT.replace(' lean="M.good"', ""))
        with self.assertRaisesRegex(AssemblyError, "not a Lean name"):
            self.build(STATEMENT.replace("M.good", "M.good,"))

    def test_modules_no_statement_links_to_are_reported(self):
        tree = self.build(STATEMENT)
        self.assertEqual(lean.unlinked_modules(tree.bricks, STATUS),
                         ["Lean: no statement links to the module M.B"])

    def test_a_fence_glued_to_a_paragraph_is_an_error(self):
        text = "# S {#sec:s}\n\n::: {#thm:a}\nThe statement.\n:::: {variant=\"x\"}\nC.\n::::\n:::\n"
        with self.assertRaisesRegex(AssemblyError, "preceded by a blank line"):
            self.build(text)


if __name__ == "__main__":
    unittest.main()
