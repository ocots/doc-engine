"""What lets a reader redo the work (reproduce.py) and the script publication/reproduce.

The script runs for real on a small published tree, with fake `lake` and `julia` first on the
PATH; the Python part uses the real Python. The Lean file it runs is tried on a real project by
test_lean_project.py.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reproduce  # noqa: E402

DECLARATION = {"name": "Work.limit", "module": "Work.Limits", "file": "lean/Work/Limits.lean",
               "first": 3, "last": 5, "kind": "theorem", "axioms": []}
NUMBERING = {
    "entries": {"thm:a": {"name": "Theorem", "number": "1.1"}},
    "bricks": {"thm:a": {"title": "Limit | unique", "lean": {"declarations": [DECLARATION]}},
               "exa:b": {"title": "Integers", "of": "thm:a", "drops": "bounded",
                         "lean": {"declarations": [dict(DECLARATION, name="Work.integers")]}},
               "thm:c": {"title": "Not linked"}}}


def with_practical_work(solutions: bool) -> dict:
    """NUMBERING with the practical work of the tree, its solutions published or not."""
    return {**NUMBERING, "files": [{"file": "tp/tp1.qmd", "label": "tp:1", "kind": "tp",
                                    "with_solutions": solutions, "page": "tp-1.html"}]}


def notebook(language: str, *cells: str) -> str:
    return json.dumps({"metadata": {"kernelspec": {"language": language}}, "cells": [
        {"cell_type": "markdown", "source": ["text"]},
        *({"cell_type": "code", "source": [c]} for c in cells)]})


class Tree(unittest.TestCase):
    """A published tree with a Lean library that uses Mathlib and one practical work in Python."""
    META = {"repository": "org/work", "julia": "1.10.11",
            "reproduce": {"lean": {"date": "2026-01-01", "machine": "a laptop", "time": "2 min",
                                   "download": "500 MB"}}}
    CODE = "print('rank', 3)"
    LEAN = True
    NUMBERING = NUMBERING

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ocots-reproduce-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.tree = self.tmp / "public"
        lean = self.tmp / "lean"
        for name, text in {
                "Work.lean": "import Work.Limits\n", "Work/Limits.lean": "-- proofs\n",
                "lakefile.toml": 'name = "Work"\n', "lean-toolchain": "leanprover/lean4:v4.35.0\n",
                "lake-manifest.json": json.dumps({"packages": [
                    {"name": "mathlib", "rev": "abc", "inputRev": "v4.35.0"}]}),
                "README.md": "for the private repository", ".gitignore": "/.lake",
                ".lake/build/x.lean": "built"}.items():
            (lean / name).parent.mkdir(parents=True, exist_ok=True)
            (lean / name).write_text(text)
        tp = self.tree / "tp/tp-1"
        tp.mkdir(parents=True)
        (tp / "tp-1.ipynb").write_text(notebook("python", "x = 1", self.CODE))
        self.readme = reproduce.write(self.tree, lean if self.LEAN else None, self.META,
                                      {"en": self.NUMBERING, "fr": self.NUMBERING},
                                      {"version": "1.0.0"})
        self.bin = self.tmp / "bin"
        self.bin.mkdir()

    def fake(self, name: str, body: str) -> None:
        (self.bin / name).write_text(f"#!/bin/sh\n{body}\n")
        (self.bin / name).chmod(0o755)

    def fake_lake(self, fails: str = "") -> None:
        """A lake that writes its calls down, and fails on the arguments that match `fails`."""
        self.fake("lake", f'echo "$*" >> "{self.tmp}/calls"\n'
                          + (f'case "$*" in {fails}) exit 1 ;; esac' if fails else ""))

    def calls(self) -> list[str]:
        f = self.tmp / "calls"
        return f.read_text().splitlines() if f.exists() else []

    def run_script(self, *args: str, stdin=subprocess.DEVNULL) -> tuple[int, str]:
        # only the tools of the system and the fakes: nothing of the machine's own versions
        path = os.pathsep.join([str(self.bin), str(Path(sys.executable).parent), "/usr/bin", "/bin"])
        r = subprocess.run([str(self.tree / "reproduce"), *args], cwd=self.tmp, text=True,
                           stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           env={"PATH": path, "HOME": str(self.tmp), "LANG": "C"}, check=False)
        return r.returncode, r.stdout


class TestTree(Tree):
    def test_the_sources_of_lean_and_nothing_else(self):
        files = {f.relative_to(self.tree / "lean").as_posix()
                 for f in (self.tree / "lean").rglob("*") if f.is_file()}
        self.assertEqual(files, {"Work.lean", "Work/Limits.lean", "lakefile.toml",
                                 "lean-toolchain", "lake-manifest.json"})

    def test_the_page_says_where_each_statement_is(self):
        page = (self.tree / "REPRODUCE.md").read_text()
        self.assertIn("| Theorem 1.1 — Limit \\| unique | `Work.limit` | "
                      "[`lean/Work/Limits.lean`](lean/Work/Limits.lean#L3-L5) |", page)
        self.assertIn("counter-model (Theorem 1.1) — Integers", page)
        self.assertNotIn("Not linked", page)
        self.assertIn("**Version 1.0.0**", page)

    def test_the_cost_is_measured_or_said_not_to_be(self):
        page = (self.tree / "REPRODUCE.md").read_text()
        self.assertIn("Measured on 2026-01-01 (a laptop): 2 min in all, 500 MB to download. "
                      "Lean itself was already installed", page)
        self.assertIn("Not measured yet.", page)  # the computations

    def test_the_page_has_every_command_of_the_script(self):
        self.fake_lake()
        _, out = self.run_script("--yes")
        ran = [line[2:] for line in out.splitlines() if line.startswith("$ ")]
        self.assertTrue(ran)
        page = (self.tree / "REPRODUCE.md").read_text()
        for command in ran:
            self.assertIn(command.replace(" --quiet --disable-pip-version-check", ""), page)

    def test_a_page_per_language(self):
        page = (self.tree / "REPRODUCE.fr.md").read_text()
        self.assertIn("# Reproduire", page)
        self.assertIn("(REPRODUCE.md)", "".join(self.readme))

    def test_the_version_in_each_language(self):
        status = {"version": None, "after": "1.0.0"}
        self.assertEqual([reproduce.version(status, reproduce.words(code)) for code in ("en", "fr")],
                         ["**Development version (after 1.0.0)**",
                          "**Version de développement (après 1.0.0)**"])

    def test_no_dead_link_in_the_page(self):
        for name in ("REPRODUCE.md", "REPRODUCE.fr.md"):
            for link in re.findall(r"\]\((?!https?:)([^)#]+)", (self.tree / name).read_text()):
                self.assertTrue((self.tree / link).exists(), f"{name}: {link}")

    def test_the_forms_and_the_workflow(self):
        forms = {f.name for f in (self.tree / ".github/ISSUE_TEMPLATE").iterdir()}
        self.assertEqual(forms, {"1-error.yml", "2-lean.yml", "3-reproduction.yml",
                                 "4-suggestion.yml", "config.yml"})
        workflow = (self.tree / ".github/workflows/reproduce.yml").read_text()
        self.assertIn("./reproduce --yes --strict", workflow)
        self.assertIn("lean-action", workflow)
        self.assertNotIn("setup-julia", workflow)  # no Julia notebook here

    def test_an_unknown_measure_is_refused(self):
        for meta in ({"lean": {"duration": "2 min"}}, {"proofs": {}}):
            with self.assertRaises(reproduce.ReproduceError):
                reproduce.measures({"reproduce": meta})


class TestScript(Tree):
    def test_everything(self):
        self.fake_lake()
        code, out = self.run_script("--yes")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls(), ["exe cache get", "build",
                                        "env lean ../reproduction/check.lean"])
        self.assertIn("rank 3", out)
        self.assertEqual(out.split("Summary")[1].count("reproduced"), 2)

    def test_a_download_is_not_accepted_without_an_answer(self):
        self.fake_lake()
        code, out = self.run_script("lean")
        self.assertEqual((code, self.calls()), (0, []))
        self.assertIn("Download: Mathlib v4.35.0 (500 MB)", out)
        self.assertIn("skipped", out)

    def test_a_missing_tool_is_said_and_strict_refuses_it(self):
        code, out = self.run_script("lean", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("Lean is not installed", out)
        self.assertEqual(self.run_script("lean", "--yes", "--strict")[0], 1)

    def test_a_proof_that_fails(self):
        for step in ("'exe cache get'", "build", "env*"):
            with self.subTest(step):
                self.fake_lake(fails=step)
                code, out = self.run_script("lean", "--yes")
                self.assertEqual(code, 1)
                self.assertIn("DIFFERS", out)

    def test_one_part_only(self):
        self.fake_lake()
        code, out = self.run_script("code", "--yes")
        self.assertEqual((code, self.calls()), (0, []), out)

    def test_an_unknown_part(self):
        self.assertEqual(self.run_script("proofs")[0], 2)


class TestFailingCode(Tree):
    CODE = "raise ValueError('no rank')"

    def test_a_notebook_that_fails(self):
        code, out = self.run_script("code", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("no rank", out)
        self.assertIn("DIFFERS", out)


class TestPublishedSolutions(TestFailingCode):
    """The notebook has its solutions: its script runs to the end, and what fails is a failure."""
    NUMBERING = with_practical_work(True)

    def test_the_script_is_run(self):
        self.assertIn("\trun\n", (self.tree / "reproduction/parts.txt").read_text())


class TestUnfinishedCode(Tree):
    """The solutions are not published: the code has what the student has to write, and a test of
    it raises an error. The script checks that it loads, and does not run it."""
    NUMBERING = with_practical_work(False)
    CODE = "raise ValueError('to complete')"

    def test_the_code_is_loaded_and_not_run(self):
        self.assertIn("\tload\n", (self.tree / "reproduction/parts.txt").read_text())
        code, out = self.run_script("code", "--yes", "--strict")
        self.assertEqual(code, 0, out)
        self.assertNotIn("to complete", out)
        self.assertEqual(out.split("Summary")[1].count("reproduced"), 1)

    def test_a_code_that_does_not_load_is_refused(self):
        (self.tree / "reproduction/tp-1.py").write_text("def rank(:\n")
        code, out = self.run_script("code", "--yes")
        self.assertEqual(code, 1, out)
        self.assertIn("DIFFERS", out)

    def test_the_page_has_the_command_of_the_script(self):
        _, out = self.run_script("code", "--yes")
        ran = [line[2:] for line in out.splitlines() if line.startswith("$ ")]
        page = (self.tree / "REPRODUCE.md").read_text().replace("'", "")
        self.assertIn(reproduce.LOAD["python"], "".join(ran))
        for command in ran:
            self.assertIn(command.replace(" --quiet --disable-pip-version-check", ""), page)

    def test_the_summary_says_that_it_was_not_run(self):
        _, out = self.run_script("code", "--yes")
        self.assertIn("not run, its solutions are not published", out)

    def test_the_page_says_what_is_checked(self):
        self.assertIn("loads", (self.tree / "REPRODUCE.md").read_text())
        self.assertIn("se charge", (self.tree / "REPRODUCE.fr.md").read_text())


class TestWithoutLean(Tree):
    LEAN = False

    def test_nothing_about_lean(self):
        self.assertFalse((self.tree / "lean").exists())
        self.assertNotIn("Lean**", "".join(self.readme))
        self.assertNotIn("elan", (self.tree / "REPRODUCE.md").read_text())
        self.assertFalse((self.tree / ".github/ISSUE_TEMPLATE/2-lean.yml").exists())
        code, out = self.run_script("lean")
        self.assertEqual(code, 2)
        self.assertIn("no part: lean", out)


class TestJulia(Tree):
    LEAN = False

    def setUp(self):
        super().setUp()
        (self.tree / "reproduction/parts.txt").write_text("code\tjulia\ttp-1\t1.10.11\n")

    def test_another_version_is_not_used(self):
        self.fake("julia", 'echo "julia version 1.13.3"')
        code, out = self.run_script("--yes")
        self.assertEqual(code, 0)
        self.assertIn("Julia 1.10.11 is not installed", out)

    def test_the_channel_of_juliaup(self):
        self.fake("juliaup", 'echo " *  1.10.11  1.10.11+0.x64"')
        self.fake("julia", f'echo "$*" >> "{self.tmp}/calls"')
        self.assertEqual(self.run_script("--yes")[0], 0)
        self.assertTrue(self.calls()[-1].startswith("+1.10.11 --project=tp/tp-1 "))

    def test_the_same_minor_version_without_juliaup(self):
        self.fake("julia", f'[ "$1" = --version ] && echo "julia version 1.10.4" || '
                           f'echo "$*" >> "{self.tmp}/calls"')
        self.assertEqual(self.run_script("--yes")[0], 0)
        self.assertTrue(self.calls()[-1].startswith("--project=tp/tp-1 "))


class TestJuliaUnfinished(TestJulia):
    def setUp(self):
        super().setUp()
        (self.tree / "reproduction/parts.txt").write_text("code\tjulia\ttp-1\t1.10.11\tload\n")

    def test_the_code_is_parsed_and_not_run(self):
        self.fake("julia", f'[ "$1" = --version ] && echo "julia version 1.10.4" || '
                           f'echo "$*" >> "{self.tmp}/calls"')
        self.assertEqual(self.run_script("--yes")[0], 0)
        instantiate, load = self.calls()
        self.assertIn("Pkg.instantiate()", instantiate)
        self.assertIn(reproduce.LOAD["julia"], load)
        self.assertTrue(load.endswith("reproduction/tp-1.jl"))


class TestWords(unittest.TestCase):
    def test_both_languages_have_the_same_words(self):
        self.assertEqual(set(reproduce.WORDS["en"]), set(reproduce.WORDS["fr"]))


if __name__ == "__main__":
    unittest.main()
