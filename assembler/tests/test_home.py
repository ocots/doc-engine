"""Tests of the cards of the home page (assembler/home.py): what a page says of itself, the order
of the cards, their picture. The page itself is tested in tests/test_filtre.py."""

import json
import tempfile
import unittest
from pathlib import Path

from assembler.home import animations, cut, first_sentence, in_order, objectives, picture
from assembler.lang import NAMES
from assembler.tree import _pandoc_json, build_tree, stringify


def sentence(text: str, **options) -> str:
    return stringify(first_sentence(json.loads(_pandoc_json(text))["blocks"][0]["c"], **options)).replace("\u00a0", " ")


class TestFirstSentence(unittest.TestCase):
    def test_the_first_of_several(self):
        self.assertEqual(sentence("One thing. Another."), "One thing.")
        self.assertEqual(sentence("Vraiment ? Oui."), "Vraiment ?")
        self.assertEqual(sentence("He says “yes.” Then no."), "He says “yes.”")
        self.assertEqual(sentence('He says "yes." Then no.'), "He says “yes.”")

    def test_an_abbreviation_does_not_end_it(self):
        self.assertEqual(sentence("See chap. 2 of the book. Then."), "See chap. 2 of the book.")
        self.assertEqual(sentence("The limit, cf. the text, exists. Then."),
                         "The limit, cf. the text, exists.")

    def test_without_a_final_mark(self):
        self.assertEqual(sentence("No mark at the end"), "No mark at the end")

    def test_a_long_one_is_cut_at_a_word(self):
        self.assertEqual(sentence("One, two, three.", limit=12), "One, two…")
        self.assertEqual(sentence("One, two, three.", limit=16), "One, two, three.")

    def test_mathematics_is_not_cut(self):
        self.assertEqual(sentence("Let $a + b + c + d$ be.", limit=12), "Let…")

    def test_notes_links_and_index_marks_are_left_out(self):
        self.assertEqual(sentence('A [word]{.idx entry="Word"} and [a link](x.html)^[a note].'),
                         "A word and a link.")

    def test_the_languages_of_a_practical_work_side_by_side(self):
        inlines = first_sentence(json.loads(_pandoc_json(
            "In [`Julia`{.julia} `Python`{.python}]{.code}."))["blocks"][0]["c"])
        self.assertEqual([i["c"][1] for i in inlines if i["t"] == "Code"], ["Julia", "Python"])


class Course(unittest.TestCase):
    """A small course written by the test: chapters a and b, tutorials and practical works."""

    CHAPTERS = {
        "a": "# A {#chap:a}\n\nWhat a is for. More.\n\n::: {#exo:a}\nDo.\n:::\n",
        "b": "# B {#chap:b}\n\n## First {#sec:b}\n\nNot an opening.\n\n::: {#exo:b}\nDo.\n:::\n",
    }

    def course(self, parts=False, **documents):
        root = Path(tempfile.mkdtemp(prefix="ocots-home-"))
        (root / "content").mkdir()
        structure = {"section": [{"id": f"chap:{x}", "file": f"{x}.qmd", "status": "published"}
                                 for x in self.CHAPTERS]}
        for name, text in self.CHAPTERS.items():
            (root / "content" / f"{name}.qmd").write_text(text)
        if parts:
            (root / "content/p.qmd").write_text("# P {#part:p}\n\nThe part.\n")
            structure = {"part": [{"id": "part:p", "file": "p.qmd", "status": "published",
                                   "section": structure["section"]}]}
        for name, text in documents.items():
            kind = name[:2]
            (root / "content" / f"{name}.qmd").write_text(f"# T {{#{kind}:{name}}}\n\n{text}\n")
            structure.setdefault(kind, []).append(
                {"id": f"{kind}:{name}", "file": f"{name}.qmd", "status": "published"})
        return root, build_tree(root, structure, "public", NAMES["en"], "chapter")

    def order(self, tree):
        return [f["label"].split(":")[1] for f in in_order(tree)]


class TestOrder(Course):
    def test_a_tutorial_follows_the_last_chapter_of_its_exercises(self):
        _, tree = self.course(td1='::: {exercise="exo:a"}\n:::',
                              td2='::: {exercise="exo:a"}\n:::\n\n::: {exercise="exo:b"}\n:::')
        self.assertEqual(self.order(tree), ["a", "td1", "b", "td2"])

    def test_its_exercises_count_before_what_it_cites(self):
        _, tree = self.course(td1='::: {exercise="exo:a"}\n:::\n\nLater, @exo:b.')
        self.assertEqual(self.order(tree), ["a", "td1", "b"])

    def test_a_practical_work_follows_what_it_cites(self):
        _, tree = self.course(tp1="About @exo:a.", td1='::: {exercise="exo:a"}\n:::')
        self.assertEqual(self.order(tree), ["a", "td1", "tp1", "b"])

    def test_one_that_draws_on_nothing_is_last(self):
        _, tree = self.course(tp1="Alone.")
        self.assertEqual(self.order(tree), ["a", "b", "tp1"])

    def test_the_chapters_of_a_part_follow_it(self):
        _, tree = self.course(parts=True, td1='::: {exercise="exo:a"}\n:::')
        self.assertEqual(self.order(tree), ["p", "a", "td1", "b"])


class TestObjectives(Course):
    def test_the_opening_or_the_objectives(self):
        root, tree = self.course(
            td1='An aside.\n\n::: {.objectives}\nPractise @exo:a. Then rest.\n:::',
            tp1="Compute $x_n$.")
        self.assertEqual(objectives(root, tree.files), {
            "chap:a": "What a is for.",      # chap:b opens on a section: it states none
            "td:td1": "Practise @exo:a.", "tp:tp1": "Compute $x_n$."})

    def test_the_list_that_the_paragraph_announces(self):
        root, tree = self.course(
            td1="::: {.objectives}\nYou can:\n\n- compute $N$ of @exo:a;\n- measure it.\n\n"
                "One hour.\n:::",
            td2="::: {.objectives}\nYou can:\n\n1. compute\n2. measure\n:::",
            tp1="A list follows.\n\n- not announced")
        found = objectives(root, tree.files)
        self.assertEqual(found["td:td1"], "You can: compute $N$ of @exo:a; measure it.")
        self.assertEqual(found["td:td2"], "You can: compute, measure")
        self.assertEqual(found["tp:tp1"], "A list follows.")


class TestCut(Course):
    def test_a_warning_for_a_chapter_and_not_for_a_tutorial(self):
        long = "A word " * 40 + "ends."
        root, tree = self.course(td1=long)
        self.assertEqual(cut(root, tree), [])
        (root / "content/a.qmd").write_text(f"# A {{#chap:a}}\n\n{long} Then more.\n")
        warning, = cut(root, tree)
        self.assertIn("a.qmd: the first sentence has 285 characters", warning)


class TestPicture(Course):
    def test_a_chapter_without_a_figure_and_a_tutorial_have_none(self):
        _, tree = self.course(tp1="Alone.")
        self.assertEqual([picture(f, tree) for f in tree.files], ["", "", ""])

    def test_the_one_that_a_document_declares(self):
        _, tree = self.course(tp1="Alone.")
        tree.files[2]["picture"] = "figures/heron.svg"
        self.assertEqual([picture(f, tree) for f in tree.files],
                         ["", "", "generated/card-tp-tp1.svg"])

    def test_the_one_that_a_chapter_declares_replaces_its_first_figure(self):
        _, tree = self.course()
        tree.bricks[0].figure = {"tex": "content/figures/one.tex"}
        for declared, path in (("fig:two", "generated/two.svg"),
                               ("figures/heron.png", "generated/card-chap-a.png")):
            tree.files[0]["picture"] = declared
            self.assertEqual(picture(tree.files[0], tree), path)

    def test_the_animated_ones(self):
        root, tree = self.course(tp1="Alone.")
        (root / "content/figures").mkdir()
        for name in ("still.tex", "moving.tex", "moving.ojs"):
            (root / "content/figures" / name).write_text("")
        for f, declared in zip(tree.files, ("fig:moving", "fig:still", "figures/heron.svg")):
            f["picture"] = declared
        self.assertEqual(animations(root, tree.files),
                         {"chap:a": "content/figures/moving.ojs"})

    def test_the_first_figure(self):
        _, tree = self.course()
        tree.bricks[0].figure = {"tex": "content/figures/one.tex"}
        self.assertEqual(picture(tree.files[0], tree), "generated/one.svg")


if __name__ == "__main__":
    unittest.main()
