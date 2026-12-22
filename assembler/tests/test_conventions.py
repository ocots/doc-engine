"""Tests des règles des conventions vérifiées sur l'arbre (assembler/conventions.py)."""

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
    return f"::: {{#{label}}}\nTexte.\n:::\n\n"


class TestP2(unittest.TestCase):
    def test_deux_boites_collees(self):
        self.assertEqual(warnings(box("def:a") + box("prop:b")), ["P2"])

    def test_une_phrase_entre_les_deux(self):
        self.assertEqual(warnings(box("def:a") + "Une phrase.\n\n" + box("prop:b")), [])

    def test_une_preuve_ne_compte_pas(self):
        proof = '::: {proof-of="prop:b"}\nPreuve.\n:::\n\n'
        self.assertEqual(warnings(box("prop:b") + proof + box("cor:c")), ["P2"])

    def test_exceptions(self):
        self.assertEqual(warnings(box("exo:a") + box("exo:b")), [])
        self.assertEqual(warnings(box("thm:a") + box("rem:b")), [])
        # ce qui sort d'une remarque reste soumis à la règle
        self.assertEqual(warnings(box("rem:a") + box("def:b")), ["P2"])

    def test_exemption(self):
        self.assertEqual(warnings("<!-- ocots-lint: ignore P2 — raison -->\n\n"
                                  + box("def:a") + box("prop:b")), [])


class TestP5(unittest.TestCase):
    def test_quatre_remarques(self):
        self.assertEqual(warnings("".join(box(f"rem:{i}") for i in range(4))), ["P5"])
        self.assertEqual(warnings("".join(box(f"rem:{i}") for i in range(3))), [])

    def test_exemption(self):
        self.assertEqual(warnings("<!-- ocots-lint: ignore P5 — raison -->\n\n"
                                  + "".join(box(f"rem:{i}") for i in range(4))), [])


if __name__ == "__main__":
    unittest.main()
