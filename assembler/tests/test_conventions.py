"""Tests of the writing rules checked on the tree (assembler/conventions.py)."""

import tempfile
import unittest
from pathlib import Path

from assembler.conventions import check
from assembler.lang import NAMES
from assembler.tree import build_tree


def warnings(text: str) -> list[str]:
    root = Path(tempfile.mkdtemp())
    (root / "content").mkdir()
    (root / "content/c.qmd").write_text("# C {#chap:c}\n\n" + text)
    tree = build_tree(root, {"section": [{"id": "chap:c", "file": "c.qmd",
                                          "status": "published"}]}, "dev", NAMES["fr"],
                      "chapter")
    return [w.split(" — ")[0] for w in check(tree)]


def box(label: str) -> str:
    return f"::: {{#{label}}}\nText.\n:::\n\n"


class TestP2(unittest.TestCase):
    def test_two_boxes_in_a_row(self):
        self.assertEqual(warnings(box("def:a") + box("prop:b")), ["P2"])

    def test_a_sentence_between_them(self):
        self.assertEqual(warnings(box("def:a") + "A sentence.\n\n" + box("prop:b")), [])

    def test_a_proof_does_not_count(self):
        proof = '::: {proof-of="prop:b"}\nProof.\n:::\n\n'
        self.assertEqual(warnings(box("prop:b") + proof + box("cor:c")), ["P2"])

    def test_exercises_and_remarks(self):
        self.assertEqual(warnings(box("exo:a") + box("exo:b")), [])
        self.assertEqual(warnings(box("thm:a") + box("rem:b")), [])
        # what comes out of a remark is still under the rule
        self.assertEqual(warnings(box("rem:a") + box("def:b")), ["P2"])

    def test_examples_introduced_together(self):
        three = box("exa:a") + box("exa:b") + box("exa:c")
        self.assertEqual(warnings("Three examples show it.\n\n" + three), [])
        # nothing introduces them: a header is not a sentence, nor is another box
        self.assertEqual(warnings(three), ["P2", "P2"])
        self.assertEqual(warnings("Text.\n\n## S {#sec:s}\n\n" + three), ["P2", "P2"])
        self.assertEqual(warnings("Text.\n\n" + box("def:d") + three), ["P2"] * 3)
        # what follows the series is still under the rule
        self.assertEqual(warnings("Two examples.\n\n" + box("exa:a") + box("exa:b")
                                  + box("def:d")), ["P2"])

    def test_exemption(self):
        self.assertEqual(warnings("<!-- ocots-lint: ignore P2 — reason -->\n\n"
                                  + box("def:a") + box("prop:b")), [])


class TestP5(unittest.TestCase):
    def test_four_remarks(self):
        self.assertEqual(warnings("".join(box(f"rem:{i}") for i in range(4))), ["P5"])
        self.assertEqual(warnings("".join(box(f"rem:{i}") for i in range(3))), [])

    def test_exemption(self):
        self.assertEqual(warnings("<!-- ocots-lint: ignore P5 — reason -->\n\n"
                                  + "".join(box(f"rem:{i}") for i in range(4))), [])


if __name__ == "__main__":
    unittest.main()
