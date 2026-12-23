"""The questions of a chapter (::: quiz): what is checked, and what a translation keeps."""

import json
import tempfile
import unittest
from pathlib import Path

from assembler import quiz
from assembler.tree import AssemblyError, _pandoc_json, build_tree, skeleton
from assembler.views import check_references

GOOD = """::: {.quiz about="def:a"}
Is it so?

- [ ] Yes

    One may think so.

- [x] No

:::: answer
It is not.
::::
:::
"""


def blocks(text: str) -> list:
    return json.loads(_pandoc_json(text))["blocks"]


class TestQuiz(unittest.TestCase):
    def one(self, text: str) -> dict:
        return blocks(text)[0]

    def refused(self, text: str, why: str):
        with self.assertRaisesRegex(AssemblyError, why):
            quiz.check("c.qmd", self.one(text))

    def test_the_ticks_and_what_it_is_about(self):
        self.assertEqual(quiz.ticks(self.one(GOOD)), [False, True])
        self.assertEqual(quiz.check("c.qmd", self.one(GOOD)), "def:a")

    def test_what_is_refused(self):
        self.refused(GOOD.replace("[x]", "[ ]"), "Is it so.*no right choice")
        self.refused(GOOD.replace("- [x] No\n", ""), "two at least")
        self.refused(GOOD.replace("[x] ", ""), "its choices are a list")
        self.refused(GOOD.replace(":::: answer\nIt is not.\n::::\n", ""), "one ::: answer")
        self.refused(GOOD.replace("Is it so?\n", ""), "starts with its question")

    def test_a_translation_keeps_the_ticks_and_their_order(self):
        self.assertEqual(skeleton(blocks(GOOD)), ["quiz def:a [ ][x]"])
        other = GOOD.replace("[ ] Yes", "[x] Oui").replace("[x] No", "[ ] Non")
        self.assertNotEqual(skeleton(blocks(GOOD)), skeleton(blocks(other)))


class TestInAChapter(unittest.TestCase):
    def tree(self, text: str, kind: str = "section"):
        folder = tempfile.TemporaryDirectory(prefix="ocots-quiz-")
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "content").mkdir()
        (root / "content/c.qmd").write_text("# C {#chap:c}\n\n::: {#def:a}\nA.\n:::\n\n" + text)
        structure = {"section": [{"id": "chap:c", "file": "c.qmd", "status": "published"}]}
        if kind == "td":
            (root / "content/c.qmd").write_text("# C {#chap:c}\n\n::: {#def:a}\nA.\n:::\n")
            (root / "content/t.qmd").write_text("# T {#td:1}\n\n" + text)
            structure["td"] = [{"id": "td:1", "file": "t.qmd", "status": "published"}]
        return build_tree(root, structure, "dev", division="chapter")

    def test_it_is_not_a_brick_and_what_it_cites_is_checked(self):
        tree = self.tree(GOOD)
        self.assertEqual([b.label for b in tree.bricks], ["def:a"])
        self.assertEqual(check_references(tree), [])
        errors = check_references(self.tree(GOOD.replace("def:a", "def:b")))
        self.assertEqual(errors, ["c.qmd: unknown reference def:b"])

    def test_its_place(self):
        with self.assertRaisesRegex(AssemblyError, "between the blocks of a chapter"):
            self.tree(":::::: {#rem:r}\nA remark.\n\n" + GOOD + "\n::::::\n")
        with self.assertRaisesRegex(AssemblyError, "not in a tutorial"):
            self.tree(GOOD, "td")


if __name__ == "__main__":
    unittest.main()
