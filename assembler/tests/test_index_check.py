"""Tests of the entries of the index that are probably mistakes (assembler/index_check.py)."""

import tempfile
import unittest
from pathlib import Path

from assembler.index_check import check
from assembler.lang import NAMES
from assembler.tree import build_tree


def warnings(*chapters: str, supplement: str = "", part: str = "", status: str = "published") -> list:
    """The warnings of a document with these chapters, chap:c1, chap:c2..."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "content").mkdir()

        def entry(name: str, text: str) -> dict:
            (root / f"content/{name}.qmd").write_text(f"# Title {{#chap:{name}}}\n\n{text}\n")
            return {"id": f"chap:{name}", "file": f"{name}.qmd", "status": status}

        structure = {"section": [entry(f"c{i}", text) for i, text in enumerate(chapters, 1)]}
        if part:
            structure["part"] = [{**entry("p", ""), "id": "part:p",
                                  "section": [entry("inside", part)]}]
            (root / "content/p.qmd").write_text("# Part {#part:p}\n\nNo mark here.\n")
        if supplement:
            structure["supplement"] = [entry("s", supplement)]
        return check(root, build_tree(root, structure, "dev", NAMES["fr"], "chapter"))


class TestNeverDefined(unittest.TestCase):
    def test_a_word_used_and_never_defined(self):
        found = warnings("A [mean]{.idxdef}.\n\nA [norm]{.idx}, and the same [norm]{.idx}.")
        self.assertEqual(len(found), 1)
        self.assertIn("“norm” is used (chap:c1) and never defined", found[0])
        self.assertEqual(found[0].page, "chap-c1.html")

    def test_the_place_is_a_label_of_the_source(self):
        # Pandoc gives an identifier to a title without label: it is nowhere in the source
        found = warnings("## S {#sec:s}\n\n### No label\n\nA [norm]{.idx}.")
        self.assertIn("(sec:s)", found[0])

    def test_a_word_defined_in_another_chapter(self):
        self.assertEqual(warnings("A [norm]{.idx}.", "A [norm]{.idxdef}."), [])

    def test_a_result_is_stated_not_defined(self):
        use = 'It is [constant]{.idx entry="Conservation"}.'
        for label in ("thm:a", "prop:a", "lem:a", "cor:a"):
            with self.subTest(label):
                self.assertEqual(warnings(f"::: {{#{label}}}\n{use}\n:::\n\nText: {use}"), [])
        for box in ("#exa:a", "#rem:a"):  # they state no result
            with self.subTest(box):
                self.assertEqual(len(warnings(f"::: {{{box}}}\n{use}\n:::")), 1)
        proof = f'::: {{#thm:t}}\nT.\n:::\n\n::: {{proof-of="thm:t"}}\n{use}\n:::'
        self.assertEqual(len(warnings(proof)), 1)

    def test_a_subentry_is_an_entry_of_its_own(self):
        found = warnings('A [set]{.idxdef entry="Set"}, an [open one]{.idx entry="Set!open"}.')
        self.assertEqual(len(found), 1)
        self.assertIn("“Set, open”", found[0])


class TestDefinedTwice(unittest.TestCase):
    def test_two_definitions(self):
        box = '::: {#def:a}\nA [norm]{.idxdef}.\n:::\n'
        found = warnings(box, "## S {#sec:s}\n\nA [norm]{.idxdef}.")
        self.assertEqual(len(found), 1)
        self.assertIn("“norm” is defined at 2 places (def:a, sec:s)", found[0])
        # two notions with the same name: the entry says which one
        self.assertIn('entry="norm!<which one>"', found[0])

    def test_the_entry_advised_can_be_copied(self):
        # a subentry and a sort key are written as in the source, not as in the index
        for entry in ("Set!open", "Etat@État!final"):
            with self.subTest(entry):
                mark = f'A [x]{{.idxdef entry="{entry}"}}.'
                found = warnings(mark, mark)
                self.assertEqual(len(found), 1)
                self.assertIn(f'entry="{entry}!<which one>"', found[0])

    def test_two_notions_with_the_same_name(self):
        self.assertEqual(warnings('A [norm]{.idxdef entry="Norm"}, then a [norm]{.idxdef '
                                  'entry="Norm!of a matrix"}.'), [])

    def test_a_definition_and_uses(self):
        self.assertEqual(warnings("A [norm]{.idxdef}, a [norm]{.idx}."), [])

    def test_the_two_variants_of_a_proof(self):
        self.assertEqual(warnings(
            '::: {#thm:t}\nT.\n:::\n\n::: {proof-of="thm:t"}\n'
            ':::: {variant="short"}\nA [norm]{.idxdef}.\n::::\n'
            ':::: {variant="full"}\nA [norm]{.idxdef}.\n::::\n:::\n'), [])


class TestAlmostTheSame(unittest.TestCase):
    def test_case_accents_plural(self):
        for one, two in (("Norm", "norm"), ("Métrique", "Metrique"), ("suite bornée", "suites bornées"),
                         ("Set!open", "Sets!open"), ("Etat@État", "État")):
            with self.subTest(one):
                found = warnings(f'A [x]{{.idxdef entry="{one}"}}, a [y]{{.idx entry="{two}"}}.')
                self.assertEqual(len(found), 1, found)
                self.assertIn("almost the same", found[0])

    def test_different_words(self):
        for one, two in (("norm", "form"), ("Set!open", "Set!closed"), ("gas", "ga"),
                         ("Space $L^p$", "Space $l^p$")):
            with self.subTest(one):
                self.assertEqual(warnings(
                    f'A [x]{{.idxdef entry="{one}"}}, a [y]{{.idxdef entry="{two}"}}.'), [])


class TestChapterWithoutMark(unittest.TestCase):
    def test_a_chapter_without_any_mark(self):
        found = warnings("A [norm]{.idxdef}.", "Nothing here.")
        self.assertEqual(len(found), 1)
        self.assertIn("chap:c2 has no mark", found[0])
        self.assertEqual(found[0].page, "chap-c2.html")

    def test_a_document_without_index(self):
        self.assertEqual(warnings("Nothing.", "Nothing."), [])

    def test_the_file_of_a_part(self):
        self.assertEqual(warnings("A [norm]{.idxdef}.", part="A [mean]{.idxdef}."), [])

    def test_a_chapter_inside_a_part(self):
        found = warnings("A [norm]{.idxdef}.", part="Nothing here.")
        self.assertEqual(len(found), 1)
        self.assertIn("chap:inside has no mark", found[0])

    def test_a_draft_is_checked_too(self):
        self.assertEqual(len(warnings("A [norm]{.idxdef}.", "Nothing here.", status="draft")), 1)


class TestSupplement(unittest.TestCase):
    """It is another PDF, with an index of its own."""

    def test_a_word_that_the_course_defines(self):
        self.assertEqual(warnings("A [norm]{.idxdef}.", supplement="The [norm]{.idx}."), [])
        self.assertEqual(warnings("A [norm]{.idxdef}.", supplement="A [norm]{.idxdef}."), [])

    def test_a_supplement_without_mark(self):
        self.assertEqual(warnings("A [norm]{.idxdef}.", supplement="Proofs."), [])

    def test_a_word_that_nothing_defines(self):
        found = warnings("A [norm]{.idxdef}.", supplement="A [mean]{.idx}.")
        self.assertEqual(len(found), 1)
        self.assertIn("“mean”", found[0])

    def test_a_word_that_only_the_supplement_defines(self):
        # a reader of the course finds no definition in its index
        self.assertEqual(len(warnings("A [norm]{.idx}.", supplement="A [norm]{.idxdef}.")), 1)


if __name__ == "__main__":
    unittest.main()
