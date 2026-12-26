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
from assembler.tree import AssemblyError, build_tree  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
