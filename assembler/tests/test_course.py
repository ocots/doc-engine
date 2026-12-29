"""Tests of what a course adds to the assembler: chapters at the top level of the
structure, statements numbered within their section (as the template ocots-book), and the
words of the work's language.

Run from the repository root: ./build test (they call `quarto pandoc`).
"""

import re
import shutil
import tempfile
import unittest
from pathlib import Path

from assembler.lang import NAMES, words
from assembler.tree import AssemblyError, build_tree

FIXTURE = Path(__file__).parent / "fixture"
# the files of the fixture, as chapters without parts
CHAPTERS = {"section": [
    {"id": "sec:first", "file": "a/1-first.qmd", "status": "published"},
    {"id": "sec:second", "file": "a/2-second.qmd", "status": "draft"},
]}


class TestChapters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = build_tree(FIXTURE, CHAPTERS, "dev", NAMES["fr"], "chapter")

    def entry(self, label):
        return self.tree.entries[label]

    def test_chapters_at_the_top_level(self):
        self.assertEqual([f["label"] for f in self.tree.files], ["sec:first", "sec:second"])
        self.assertEqual(self.entry("sec:first").number, "1")
        self.assertEqual(self.entry("sec:second").number, "2")

    def test_latex_counters_of_a_book(self):
        self.assertEqual(self.entry("sec:first").counter, "chapter")
        self.assertEqual(self.entry("sec:sub").counter, "section")

    def test_statements_numbered_within_their_section(self):
        # def:object is before the first ##: section 0 of chapter 1, as LaTeX does
        self.assertEqual(self.entry("def:object").number, "1.0.1")
        self.assertEqual(self.entry("thm:main").number, "1.1.1")
        self.assertEqual(self.entry("thm:main").value, 1)

    def test_french_names(self):
        self.assertEqual(self.entry("sec:first").name, "Chapitre")
        self.assertEqual(self.entry("sec:sub").name, "Section")
        self.assertEqual(self.entry("thm:main").name, "Théorème")
        self.assertEqual(self.entry("def:object").name, "Définition")

    def test_the_public_edition_leaves_out_drafts(self):
        tree = build_tree(FIXTURE, CHAPTERS, "public", NAMES["fr"], "chapter")
        self.assertEqual([f["label"] for f in tree.files], ["sec:first"])

    def test_a_chapter_outside_the_parts_comes_before_them(self):
        first, second = CHAPTERS["section"]
        tree = build_tree(FIXTURE, {
            "part": [{"id": "part:one", "file": "a/0-part.qmd", "status": "published",
                      "section": [second]}],
            "section": [first]}, "dev", NAMES["fr"], "chapter")
        self.assertEqual([f["label"] for f in tree.files],
                         ["sec:first", "part:one", "sec:second"])
        # a part does not start the numbers of the chapters again
        self.assertEqual([tree.entries[f["label"]].number for f in tree.files], ["1", "I", "2"])

    def test_a_supplement_is_numbered_apart_in_letters(self):
        first, second = CHAPTERS["section"]
        exercises = {"id": "sec:exercises", "file": "a/3-exercises.qmd", "status": "published"}
        tree = build_tree(FIXTURE, {"section": [first, exercises], "supplement": [second]},
                          "dev", NAMES["fr"], "chapter")
        self.assertEqual([f["label"] for f in tree.files],
                         ["sec:first", "sec:exercises", "sec:second"])
        self.assertEqual([tree.entries[f["label"]].number for f in tree.files], ["1", "2", "A"])
        inside = [e for e in tree.entries.values() if e.file == second["file"]]
        self.assertEqual({e.page for e in inside}, {"complements.pdf"})
        self.assertTrue(all(e.number.startswith("A") for e in inside if e.counter), inside)
        article = build_tree(FIXTURE, {"section": [first], "supplement": [second]}, "dev",
                             NAMES["fr"], "section")
        self.assertEqual(article.entries["sec:second"].number, "A")
        self.assertEqual([f["label"] for f in build_tree(  # a draft, as any other
            FIXTURE, {"section": [first], "supplement": [second]}, "public", NAMES["fr"],
            "chapter").files], ["sec:first"])

    def test_a_supplement_has_neither_slides_nor_picture(self):
        for key in ("slides", "picture", "short"):
            entry = {"id": "sec:second", "file": "a/2-second.qmd", "status": "draft", key: "x"}
            with self.subTest(key), self.assertRaisesRegex(AssemblyError, f"unknown key '{key}'"):
                build_tree(FIXTURE, {"supplement": [entry]}, "dev", NAMES["fr"], "chapter")

    def test_a_part_has_no_picture(self):
        part = {"id": "part:one", "file": "a/0-part.qmd", "status": "published",
                "picture": "fig:one"}
        with self.assertRaisesRegex(AssemblyError, "unknown key 'picture'"):
            build_tree(FIXTURE, {"part": [part]}, "dev", NAMES["fr"], "chapter")

    def test_unknown_division_and_language(self):
        with self.assertRaises(AssemblyError):
            build_tree(FIXTURE, CHAPTERS, "dev", NAMES["fr"], "book")
        with self.assertRaises(ValueError):
            words("de")


class TestAssumptions(unittest.TestCase):
    """An assumption: H1, H2, … through the whole document, as the template prints it."""

    def tree(self, division, more=""):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
        for name, labels in (("a/1-first.qmd", ("hyp:state", "hyp:cost")),
                             ("a/2-second.qmd", ("hyp:time",))):
            file = root / "content" / name
            file.write_text(file.read_text() + "".join(
                f"\n::: {{#{x}}}\nThe map is smooth.\n:::\n\nUnder @{x}.\n" for x in labels) + more)
            more = ""
        return build_tree(root, CHAPTERS, "dev", NAMES["fr"], division)

    def test_one_count_for_the_whole_document(self):
        for division in ("chapter", "section"):
            with self.subTest(division=division):
                entries = self.tree(division).entries
                self.assertEqual([(entries[x].name, entries[x].number, entries[x].counter)
                                  for x in ("hyp:state", "hyp:cost", "hyp:time")],
                                 [("Hypothèse", n, "assumption") for n in ("H1", "H2", "H3")])

    def test_the_theorems_keep_their_numbers(self):
        self.assertEqual(self.tree("chapter").entries["thm:main"].number, "1.1.1")

    def test_it_has_no_lean_statement(self):
        with self.assertRaises(AssemblyError):
            self.tree("chapter", '\n::: {#hyp:lean lean="M.good"}\nText.\n:::\n')


class TestWords(unittest.TestCase):
    def test_every_language_has_every_word(self):
        for table in (words("en"), words("fr")):
            self.assertEqual(set(table["names"]), set(NAMES["en"]))
            self.assertEqual(set(table["strings"]), set(words("en")["strings"]))

    def test_a_document_is_not_a_course(self):
        course = re.compile(r"\b(cours|course|lecture notes|poly|polycopié)\b", re.IGNORECASE)
        for language in NAMES:
            strings = words(language, "document")["strings"]
            self.assertEqual(set(strings), set(words(language)["strings"]))
            self.assertEqual([k for k, text in strings.items() if course.search(text)], [])
            fields = {k: set(re.findall(r"{\w+}", text)) for k, text in strings.items()}
            self.assertEqual(fields, {k: set(re.findall(r"{\w+}", text))
                                      for k, text in words(language)["strings"].items()})


if __name__ == "__main__":
    unittest.main()


EXERCISES = {"id": "sec:exercises", "file": "a/3-exercises.qmd", "status": "published"}
TUTORIALS = {"section": CHAPTERS["section"] + [EXERCISES],
             "td": [{"id": "td:1", "file": "td/t1.qmd", "status": "published"}]}


class TestTutorials(unittest.TestCase):
    """A tutorial includes its exercises from the course (they live in a chapter)."""

    def tree(self, edition="dev", solutions="draft", chapter=None, td_file="td/t1.qmd"):
        chapter = dict(EXERCISES, **(chapter or {}))
        structure = {"section": CHAPTERS["section"] + [chapter],
                     "td": [dict(TUTORIALS["td"][0], solutions=solutions, file=td_file)]}
        return build_tree(FIXTURE, structure, edition, NAMES["fr"], "chapter")

    def tutorial(self, tree):
        return next(f for f in tree.files if f["kind"] == "td")

    def test_numbered_apart(self):
        tree = self.tree()
        e = tree.entries
        self.assertEqual((e["td:1"].name, e["td:1"].number), ("TD", "1"))
        self.assertEqual(e["sec:t1-second"].number, "2")
        # exercises 1, 2 in the tutorial; in the course, they keep their number
        self.assertEqual(self.tutorial(tree)["exercises"], {"exo:one": 1, "exo:two": 2})
        self.assertEqual([e["exo:one"].number, e["exo:two"].number], ["3.1.1", "3.1.2"])
        self.assertEqual(e["exo:two"].name, "Exercice")
        self.assertEqual(e["thm:main"].number, "1.1.1")

    def test_the_exercises_are_bricks_of_the_course_once(self):
        tree = self.tree()
        self.assertEqual([b.file for b in tree.bricks if b.label == "exo:one"],
                         ["a/3-exercises.qmd"])

    def test_solutions_of_the_course_are_public_by_default(self):
        labels = lambda t: [b.label for b in t.bricks if b.kind == "solution"]
        self.assertEqual(labels(self.tree("dev")), ["solution:exo:one"])
        self.assertEqual(labels(self.tree("public")), ["solution:exo:one"])
        # a chapter may keep them for the teachers...
        draft = {"solutions": "draft"}
        self.assertEqual(labels(self.tree("public", chapter=draft)), [])
        # ...but a tutorial that publishes its solutions publishes theirs
        self.assertEqual(labels(self.tree("public", "published", chapter=draft)),
                         ["solution:exo:one"])

    def test_a_tutorial_writes_no_exercise(self):
        with self.assertRaises(AssemblyError) as err:
            self.tree(td_file="td/t-own.qmd")
        self.assertIn('::: {exercise="exo:own"}', str(err.exception))

    def test_an_exercise_is_included_once(self):
        with self.assertRaises(AssemblyError):
            self.tree(td_file="td/t-twice.qmd")

    def test_an_exercise_of_a_draft_chapter(self):
        with self.assertRaises(AssemblyError) as err:
            self.tree("public", chapter={"status": "draft"})
        self.assertIn("draft", str(err.exception))

    def test_only_a_tutorial_includes(self):
        structure = {"section": CHAPTERS["section"] + [EXERCISES],
                     "tp": [{"id": "tp:1", "file": "td/t1.qmd", "status": "published"}]}
        with self.assertRaises(AssemblyError):
            build_tree(FIXTURE, structure, "dev", NAMES["fr"], "chapter")

    def test_a_solution_of_nothing_is_an_error(self):
        from assembler.views import check_references
        tree = self.tree()
        sol = next(b for b in tree.bricks if b.kind == "solution")
        sol.target = "exo:missing"
        self.assertIn("a/3-exercises.qmd: solution:exo:one: solution of an unknown exercise",
                      check_references(tree))


class TestAnswers(unittest.TestCase):
    """An exercise holds its solution: ::: answer divs after the questions they answer."""

    def tree(self, file):
        structure = {"section": CHAPTERS["section"] + [
            {"id": file.split("/")[1].split(".")[0].split("-", 1)[1].join(["sec:", ""]),
             "file": file, "status": "published"}]}
        return build_tree(FIXTURE, structure, "dev", NAMES["fr"], "chapter")

    def test_the_answers_are_the_solution(self):
        tree = TestTutorials().tree()
        sol = next(b for b in tree.bricks if b.kind == "solution")
        self.assertEqual((sol.label, sol.target, sol.file),
                         ("solution:exo:one", "exo:one", "a/3-exercises.qmd"))
        # right after its exercise
        labels = [b.label for b in tree.bricks]
        self.assertEqual(labels.index("solution:exo:one"), labels.index("exo:one") + 1)

    def test_a_solution_apart_is_an_error(self):
        with self.assertRaises(AssemblyError) as err:
            self.tree("a/4-old-solution.qmd")
        self.assertIn("::: answer", str(err.exception))

    def test_an_answer_outside_an_exercise_is_an_error(self):
        with self.assertRaises(AssemblyError) as err:
            self.tree("a/5-stray-answer.qmd")
        self.assertIn("outside an exercise", str(err.exception))

    def test_a_translation_has_the_same_answers(self):
        from assembler.tree import skeleton, read_ast
        sk = skeleton(read_ast(FIXTURE / "content/a/3-exercises.qmd"))
        self.assertIn("exo:one (full) answers=1", sk)


SHORT = """:::: answer
::::: {variant="short"}
Short, see @def:a.
:::::
::::: {variant="full"}
Whole, see @def:b.
:::::
::::
"""


class TestShortAnswers(unittest.TestCase):
    """An answer may have a short version; the solution then has two variants."""

    def tree(self, answers):
        root = Path(tempfile.mkdtemp(prefix="ocots-short-"))
        self.addCleanup(shutil.rmtree, root)
        (root / "content").mkdir()
        (root / "content/c.qmd").write_text(
            "# C {#chap:c}\n\n::: {#def:a}\nA.\n:::\n\n::: {#def:b}\nB.\n:::\n\n"
            "::: {#exo:e}\nDo it.\n\n" + answers + ":::\n")
        return build_tree(root, {"section": [{"id": "chap:c", "file": "c.qmd",
                                              "status": "published"}]},
                          "dev", NAMES["fr"], "chapter")

    def solution(self, answers):
        return next(b for b in self.tree(answers).bricks if b.kind == "solution")

    def refused(self, answers, message):
        with self.assertRaises(AssemblyError) as err:
            self.tree(answers)
        self.assertIn(message, str(err.exception))

    def test_one_version(self):
        self.assertEqual(self.solution(":::: answer\nWhole.\n::::\n").variants, ["full"])

    def test_two_versions_with_their_references(self):
        sol = self.solution(SHORT)
        self.assertEqual(sol.variants, ["short", "full"])
        self.assertEqual(sol.refs, {"short": {"def:a"}, "full": {"def:b"}})

    def test_an_answer_without_a_short_version_is_in_both(self):
        sol = self.solution(SHORT + "\n:::: answer\nAlso @exo:e.\n::::\n")
        self.assertEqual(sol.refs, {"short": {"def:a", "exo:e"}, "full": {"def:b", "exo:e"}})

    def test_what_is_refused(self):
        self.refused(SHORT.replace('"full"', '"long"'), "its variants are short and full")
        self.refused(SHORT.replace('"full"', '"short"'), "appears twice")
        self.refused(SHORT.replace(":::: answer\n", ":::: answer\nText.\n\n", 1),
                     "contains only variant blocks")
        self.refused(SHORT.replace(":::: answer\n", ":::: answer\n### Title\n\n", 1),
                     "contains only variant blocks")
        self.refused(SHORT.replace("Whole", "$$x \\label{eq:x}$$ Whole"), "labelled equation")

    def test_a_translation_has_the_same_versions(self):
        from assembler.tree import read_ast, skeleton
        root = Path(tempfile.mkdtemp(prefix="ocots-short-"))
        self.addCleanup(shutil.rmtree, root)
        (root / "c.qmd").write_text("::: {#exo:e}\nDo it.\n\n" + SHORT + ":::\n")
        self.assertEqual(skeleton(read_ast(root / "c.qmd")),
                         ["exo:e (full) answers=1 answer 1 (short, full)"])


class TestTranslations(unittest.TestCase):
    """A translation is a file of the same skeleton: the same numbers in every language."""

    def test_a_translated_file_is_read(self):
        tree = build_tree(FIXTURE, CHAPTERS, "dev", NAMES["fr"], "chapter", translation="fr")
        first, second = tree.files
        self.assertEqual((first["file"], first["translation-of"]),
                         ("a/1-first.fr.qmd", "a/1-first.qmd"))
        self.assertTrue(second["untranslated"])  # read in its original language
        original = build_tree(FIXTURE, CHAPTERS, "dev", NAMES["fr"], "chapter")
        self.assertEqual({k: e.number for k, e in tree.entries.items()},
                         {k: e.number for k, e in original.entries.items()})

    def test_a_translation_keeps_the_skeleton(self):
        with self.assertRaises(AssemblyError) as err:
            build_tree(FIXTURE, CHAPTERS, "dev", NAMES["fr"], "chapter", translation="de")
        self.assertIn("a/1-first.de.qmd: not the skeleton of a/1-first.qmd", str(err.exception))

    def test_metadata_of_a_language(self):
        import assemble
        meta = {"language": "fr", "translations": ["en"], "title": "Suites",
                "en": {"title": "Sequences"}}
        en = assemble.languages(meta, "en")
        self.assertEqual((en["title"], en["language"], en["original-language"]),
                         ("Sequences", "en", "fr"))
        self.assertNotIn("en", en)
        self.assertEqual(assemble.languages(meta, None)["title"], "Suites")
        with self.assertRaises(ValueError):
            assemble.languages(meta, "de")
        # the same page in the other language: a translation is in <code>/
        self.assertEqual(assemble.alternates(assemble.languages(meta, None)),
                         [{"language": "en", "name": "English", "prefix": "en/"}])
        self.assertEqual(assemble.alternates(en),
                         [{"language": "fr", "name": "Français", "prefix": "../"}])


class TestPracticalWorks(unittest.TestCase):
    def test_cells_are_read_as_code(self):
        # a Quarto cell ```{julia} is not text: the bricks after it are read
        structure = dict(TUTORIALS,
                         tp=[{"id": "tp:1", "file": "tp/p1.qmd", "status": "published"}])
        tree = build_tree(FIXTURE, structure, "dev", NAMES["fr"], "chapter")
        e = tree.entries
        self.assertEqual((e["tp:1"].name, e["tp:1"].number), ("TP", "1"))
        # numbered apart from the tutorial
        self.assertEqual([e["exo:code"].number, e["exo:after"].number], ["1", "2"])
        self.assertIn("solution:exo:code", [b.label for b in tree.bricks])

    def test_a_multilanguage_practical_work_is_declared(self):
        structure = dict(TUTORIALS, tp=[{
            "id": "tp:2", "file": "tp/pmulti.qmd", "status": "published",
            "programming-languages": ["julia", "python"]}])
        tree = build_tree(FIXTURE, structure, "dev", NAMES["fr"], "chapter")
        tp = next(f for f in tree.files if f["kind"] == "tp")
        self.assertEqual(tp["programming-languages"], ["julia", "python"])
        self.assertEqual(tp["programming-pages"],
                         {"julia": "tp-2-julia.html", "python": "tp-2-python.html"})
        self.assertEqual(tp["page"], "tp-2-julia.html")
        self.assertEqual(tree.entries["exo:multi"].page, "tp-2-julia.html")

    def test_a_multilanguage_practical_work_validates_its_source(self):
        structure = dict(TUTORIALS, tp=[{
            "id": "tp:1", "file": "tp/p1.qmd", "status": "published",
            "programming-languages": ["julia", "python"]}])
        with self.assertRaisesRegex(Exception, "outside a .code group"):
            build_tree(FIXTURE, structure, "dev", NAMES["fr"], "chapter")
