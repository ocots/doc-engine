"""A faulty source is refused, with a message that says which file, and what to change.

Run from the repository root: ./build test (they call `quarto pandoc`).
"""

import contextlib
import copy
import io
import shutil
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import assemble  # noqa: E402
from assembler import activities, slides  # noqa: E402
from assembler.tree import AssemblyError, build_tree, check_translation  # noqa: E402
from assembler.views import check_references  # noqa: E402

FIXTURE = Path(__file__).parent / "fixture"
STRUCTURE = tomllib.loads((FIXTURE / "content/structure.toml").read_text())


class TestStructure(unittest.TestCase):
    def refused(self, structure, message):
        for edition in ("dev", "public"):  # the public one must not leave it out silently
            with self.subTest(edition), self.assertRaises(AssemblyError) as e:
                build_tree(FIXTURE, structure, edition)
            self.assertIn(message, str(e.exception))

    def test_a_misspelt_status(self):
        s = copy.deepcopy(STRUCTURE)
        s["part"][0]["section"][0]["status"] = "publised"
        self.refused(s, "a/1-first.qmd: status 'publised' is not 'published' or 'draft'")

    def test_a_missing_status(self):
        s = copy.deepcopy(STRUCTURE)
        del s["part"][0]["status"]
        self.refused(s, "a/0-part.qmd: status is missing: 'published' or 'draft'")

    def test_the_misspelt_status_and_solutions_of_a_tutorial(self):
        td = {"id": "td:1", "file": "td/t1.qmd", "status": "published"}
        self.refused(STRUCTURE | {"td": [td | {"status": "Published"}]},
                     "td/t1.qmd: status 'Published' is not")
        self.refused(STRUCTURE | {"td": [td | {"solutions": "publised"}]},
                     "td/t1.qmd: solutions 'publised' is not")

    def test_a_file_that_does_not_exist(self):
        s = {"section": [{"id": "sec:a", "file": "a/none.qmd", "status": "published"}]}
        self.refused(s, "content/structure.toml: no file content/a/none.qmd")

    def test_an_unknown_table_or_key(self):
        td = {"id": "td:1", "file": "td/t1.qmd", "status": "published"}
        where = "content/structure.toml: "
        self.refused(STRUCTURE | {"tds": [td]}, where + "unknown table 'tds'")
        # a draft solution would be published, slides would be left out
        self.refused(STRUCTURE | {"td": [td | {"solution": "draft"}]},
                     where + "[[td]] td/t1.qmd: unknown key 'solution': did you mean 'solutions'?")
        s = copy.deepcopy(STRUCTURE)
        s["part"][0]["section"][0]["slide"] = "a/1.slides.qmd"
        self.refused(s, where + "[[part.section]] a/1-first.qmd: unknown key 'slide': did you "
                                "mean 'slides'?")
        self.refused(STRUCTURE | {"exam": [td | {"yaer": "2026"}]},
                     "unknown key 'yaer': did you mean 'year'?")

    def test_an_entry_without_label_or_file(self):
        td = {"id": "td:1", "file": "td/t1.qmd", "status": "published"}
        for key, name in (("id", "td/t1.qmd"), ("file", "td:1")):
            entry = {k: v for k, v in td.items() if k != key}
            self.refused(STRUCTURE | {"td": [entry]},
                         f"content/structure.toml: [[td]] {name}: {key} is missing")
        self.refused(STRUCTURE | {"td": [{"status": "published"}]},
                     "[[td]] number 1: id is missing")

    def test_a_table_with_one_bracket(self):
        td = {"id": "td:1", "file": "td/t1.qmd", "status": "published"}
        self.refused(STRUCTURE | {"td": td}, "a td is declared by [[td]], with two brackets")

    def test_an_id_used_twice(self):
        td = {"id": "td:1", "file": "td/t1.qmd", "status": "published"}
        self.refused(STRUCTURE | {"td": [td], "tp": [td | {"file": "tp/tp1.qmd"}]},
                     "[[tp]] tp/tp1.qmd: the id td:1 is already the one of td/t1.qmd")


class TestBlocks(unittest.TestCase):
    def tree(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "content").mkdir()
            (Path(tmp) / "content/a.qmd").write_text(text)
            return build_tree(Path(tmp), {"section": [
                {"id": "sec:a", "file": "a.qmd", "status": "published"}]}, "dev")

    def test_an_unclosed_block(self):
        with self.assertRaises(AssemblyError) as e:
            self.tree("# A {#sec:a}\n\n::: {#thm:x}\nNo end.\n\nMore text.\n")
        self.assertIn("a.qmd: the block opened at line 3 is not closed", str(e.exception))

    def test_a_closed_block(self):
        self.assertIn("thm:x", self.tree("# A {#sec:a}\n\n::: {#thm:x}\nIts end.\n:::\n").entries)

    def test_an_unknown_prefix(self):
        for text in ("::: {#thn:x}\nA.\n:::\n",
                     "::: {#thm:y}\n:::: {#thn:x}\nA.\n::::\n:::\n",
                     "::: {.note}\n:::: {#thn:x}\nA.\n::::\n:::\n"):
            with self.subTest(text), self.assertRaises(AssemblyError) as e:
                self.tree("# A {#sec:a}\n\n" + text)
            self.assertIn("a.qmd", str(e.exception))
            self.assertIn("thn:x: unknown prefix 'thn:'", str(e.exception))

    def test_a_label_without_prefix(self):
        self.tree("# A {#sec:a}\n\n::: {#a-place}\nA.\n:::\n")

    def refused(self, text, *messages):
        with self.subTest(text), self.assertRaises(AssemblyError) as e:
            self.tree("# A {#sec:a}\n\n" + text)
        self.assertTrue(str(e.exception).startswith("a.qmd: "), str(e.exception))
        for message in messages:
            self.assertIn(message, str(e.exception))

    def test_a_label_that_is_not_read_as_one(self):
        for opening in ("{rem:x}", "rem:x", "{#rem:x"):
            self.refused(f"::: {opening}\nA.\n:::\n", f"'::: {opening}'", "write ::: {#rem:x}")
        for label in ("rem:première", "rem:"):
            self.refused(f"::: {{#{label}}}\nA.\n:::\n", f"'{label}' is not a label")
        self.refused("::: {# rem:x}\nA.\n:::\n", '::: {#label .class key="value"}')

    def test_a_misspelt_class_or_attribute(self):
        for text, message in (
                ("::: answr\nA.\n:::\n", "unknown class 'answr': did you mean 'answer'?"),
                ("::: {.objectifs}\nA.\n:::\n", "did you mean 'objectives'?"),
                ('::: {#exa:x plcae="prose"}\nA.\n:::\n',
                 "exa:x: unknown attribute 'plcae': did you mean 'place'?"),
                ('::: {proof_of="thm:x"}\nA.\n:::\n', "did you mean 'proof-of'?"),
                ("A [word]{.idxdf}.\n", "unknown class 'idxdf': did you mean 'idxdef'?"),
                ("## Title {.bonuss}\n", "did you mean 'bonus'?")):
            self.refused(text, message)

    def test_the_other_classes_and_attributes_are_left_alone(self):
        self.tree("# A {#sec:a}\n\n::: {.note}\nA.\n:::\n\n::: {.columns}\n"
                  ':::: {.column width="50%"}\nA [b]{.smallcaps lang="fr"}.\n::::\n:::\n\n'
                  '## Title {.unnumbered .unlisted data-id="x"}\n\n'
                  "::: {.callout-tip collapse=\"true\"}\nA.\n:::\n")

    def test_a_formula_that_is_not_closed(self):
        self.refused("Let $x be a number.\n", "a '$' is read as text", "Let $x be a number.")
        self.refused("Let $ x $ be a number.\n", "a space just inside its $")
        self.refused("It costs 3 \\$.\n\nLet $x be.\n", "\u201cLet $x be.\u201d")

    def test_a_dollar_sign(self):
        self.tree("# A {#sec:a}\n\nIt costs 3 \\$, or `$x`, and $y$.\n\n"
                  "$$\nx = 3\\$\n$$\n\n```sh\necho $HOME\n```\n")

    def test_the_title_has_the_label_of_the_structure(self):
        for title in ("# A", "# A {#sec:b}"):
            with self.subTest(title), self.assertRaisesRegex(
                    AssemblyError, r"a\.qmd: the title must be \{#sec:a\}"):
                self.tree(title + "\n\nText.\n")

    def test_a_label_defined_twice(self):
        self.refused("::: {#rem:x}\nA.\n:::\n\n::: {#rem:x}\nB.\n:::\n",
                     "label defined twice: rem:x (first in a.qmd)")

    def test_what_is_wrong_with_a_block_names_the_file(self):
        self.refused('::: {#exa:x of="thm:x" place="here"}\nA.\n:::\n',
                     "exa:x: place 'here'")
        self.refused("::: {#thm:x}\nA [b]{.hyp}.\n:::\n", "has no name")
        tree = self.tree('# A {#sec:a}\n\n::: {proof-of="thm:none"}\nA.\n:::\n')
        self.assertIn("a.qmd: proof:thm:none: proof of an unknown statement",
                      check_references(tree))


class TestOtherFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "content/a").mkdir(parents=True)

    def write(self, name, text):
        (self.root / "content" / name).write_text(text)

    def test_the_slides_have_the_title_of_their_chapter(self):
        self.write("a/a.qmd", "# A {#sec:a}\n\nText.\n")
        structure = {"section": [{"id": "sec:a", "file": "a/a.qmd", "status": "published",
                                  "slides": "a/a.slides.qmd"}]}
        for label, expected in (("sec:a", []), ("sec:b", [
                "a/a.slides.qmd: the title must be {#sec:a}, the one of its chapter"])):
            self.write("a/a.slides.qmd", f"# A {{#{label}}}\n\n## One\n\nText.\n")
            tree = build_tree(self.root, structure, "dev")
            self.assertEqual(slides.read_slides(self.root, tree)[1], expected)

    def test_a_translation_names_its_file(self):
        self.write("a/a.qmd", "# A {#sec:a}\n\n::: {#rem:x}\nA.\n:::\n")
        self.write("a/a.fr.qmd", "# A {#sec:a}\n\n::: {#rem:y}\nA.\n:::\n")
        with self.assertRaisesRegex(AssemblyError, r"^a/a\.fr\.qmd: not the skeleton of a/a\.qmd"):
            check_translation(self.root, "a/a.qmd", "a/a.fr.qmd")
        self.write("a/a.fr.qmd", "# A {#sec:a}\n\n::: {rem:x}\nA.\n:::\n")
        with self.assertRaisesRegex(AssemblyError, r"^a/a\.fr\.qmd: '::: \{rem:x\}'"):
            check_translation(self.root, "a/a.qmd", "a/a.fr.qmd")

    def test_the_activities(self):
        for text, message in (
                ('[[activity]]\nname = "a"\nabuot = "thm:x"\n',
                 "unknown key 'abuot': did you mean 'about'?"),
                ('[[activities]]\nname = "a"\n', "unknown table 'activities'"),
                ('[activity]\nname = "a"\n', "with two brackets")):
            self.write("activities.toml", text)
            with self.subTest(text), self.assertRaises(activities.ActivityError) as e:
                activities.load(self.root, "en")
            self.assertIn("content/activities.toml", str(e.exception))
            self.assertIn(message, str(e.exception))


class TestToml(unittest.TestCase):
    def test_a_toml_file_that_cannot_be_read_is_named(self):
        for name in ("structure.toml", "metadata.toml"):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                shutil.copytree(FIXTURE, tmp, dirs_exist_ok=True)
                (Path(tmp) / "content/metadata.toml").write_text('title = "A"\nlanguage = "en"\n')
                with (Path(tmp) / "content" / name).open("a") as f:
                    f.write("\nstatus = \n")
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    code = assemble.main(["--root", tmp])
                self.assertEqual(code, 1)
                self.assertIn(f"content/{name}: Invalid value", out.getvalue())

    def assemble(self, metadata):
        """The exit code and the messages of the command, with this metadata.toml."""
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(FIXTURE, tmp, dirs_exist_ok=True)
            (Path(tmp) / "content/metadata.toml").write_text(metadata)
            (Path(tmp) / "render").mkdir()
            shutil.copy(Path(__file__).parents[3] / "render/_slides.yml", Path(tmp) / "render")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = assemble.main(["--root", tmp])
        return code, out.getvalue()

    def test_faulty_metadata(self):
        title = 'title = "A"\nlanguage = "en"\npdf = "poly"\n'
        for metadata, message in (
                ('language = "en"\npdf = "poly"\n', "title is missing"),
                (title + 'subtitel = "B"\n', "unknown key 'subtitel': did you mean 'subtitle'?"),
                (title + '[fr]\ntitel = "B"\n', "[fr] unknown key 'titel': did you mean 'title'?"),
                (title + 'translations = "fr"\n', "translations is a list"),
                (title + 'translations = ["xx"]\n', "translations: 'xx' is not one of en, fr"),
                (title + 'kind = "article"\n', "kind: 'article' is not one of"),
                (title + '[author]\nname = "A"\n', "an author is declared by [[author]]"),
                (title + '[[author]]\nemail = "a"\n', "[[author]] number 1: name is missing")):
            with self.subTest(metadata):
                code, out = self.assemble(metadata)
                self.assertEqual(code, 1)
                self.assertIn("content/metadata.toml: " + message, out)

    def test_a_file_missing_when_the_pages_are_written(self):
        title = 'title = "A"\nlanguage = "en"\npdf = "poly"\nmine = "kept"\n'
        self.assertEqual(self.assemble(title)[0], 0, self.assemble(title)[1])
        code, out = self.assemble(title + 'illustration = "none.svg"\n')
        self.assertEqual(code, 1)
        self.assertIn("content/metadata.toml: illustration = 'none.svg': no file", out)


if __name__ == "__main__":
    unittest.main()
