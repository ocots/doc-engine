"""Tests of ./build checks (verify.py): the scripts of code/checks/, each in its own process.

Julia is replaced by a small program at the head of the PATH: it prints the script it runs and
fails when that script contains FAIL, as the real one fails on an error.
"""

import argparse
import contextlib
import io
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import build  # noqa: E402
import host  # noqa: E402
import verify  # noqa: E402

FAKE_JULIA = f"""#!{sys.executable}
import sys
from pathlib import Path
script = Path(sys.argv[-1])
with open(Path(__file__).parent / "calls", "a") as calls:
    calls.write(" ".join(sys.argv[1:]) + "\\n")
if not script.is_file():  # `-e "using Pkg; ..."`: nothing to read
    sys.exit(0)
text = script.read_text()
print("ran " + script.name)
if "FAIL" in text:
    print("Test Failed at " + script.name)
    sys.exit(1)
"""

CHAPTER = """
# The sequence {#sec:suite}

::: {#def:tir}
A definition.
:::

::: {#exo:sature .unnumbered}
An exercise, and [a link](page.html#thm:not-a-label).
:::
"""


class TestVerify(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        julia = self.bin / "julia"
        julia.write_text(FAKE_JULIA)
        julia.chmod(julia.stat().st_mode | stat.S_IEXEC)
        (self.root / "content").mkdir()
        (self.root / "content/chapter.qmd").write_text(CHAPTER)
        for module, name, value in (
                (host, "ROOT", self.root),
                (host, "ENV", {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}"})):
            p = mock.patch.object(module, name, value)
            p.start()
            self.addCleanup(p.stop)

    def script(self, name, text="", folder="code/checks"):
        path = self.root / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def calls(self):
        file = self.bin / "calls"
        return file.read_text().splitlines() if file.exists() else []

    def verify(self, only=None):
        """What it said on both streams, and the error that stopped it, if any."""
        out = io.StringIO()
        error = None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                verify.run(only)
            except host.BuildError as e:
                error = str(e)
        return out.getvalue(), error

    def test_every_script_runs_in_its_own_process(self):
        self.script("def-tir.jl")
        self.script("exo-sature.jl")
        said, error = self.verify()
        self.assertIsNone(error)
        self.assertEqual(sorted(self.calls()), ["def-tir.jl", "exo-sature.jl"])
        self.assertIn("2 scripts passed", said)

    def test_a_failing_script_is_shown_with_its_output_and_stops_the_command(self):
        self.script("def-tir.jl")
        self.script("exo-sature.jl", "FAIL")
        said, error = self.verify()
        self.assertIn("1 of 2", error)
        self.assertIn("Test Failed at exo-sature.jl", said)
        self.assertNotIn("ran def-tir.jl", said)  # the output of those that pass stays out

    def test_every_failure_is_shown_not_only_the_first(self):
        self.script("def-tir.jl", "FAIL")
        self.script("exo-sature.jl", "FAIL")
        said, error = self.verify()
        self.assertIn("2 of 2", error)
        self.assertIn("Test Failed at def-tir.jl", said)
        self.assertIn("Test Failed at exo-sature.jl", said)

    def test_only_the_scripts_whose_name_contains_the_text(self):
        self.script("def-tir.jl")
        self.script("exo-sature.jl")
        self.script("sec-suite.jl")
        self.assertIsNone(self.verify("sat")[1])
        self.assertEqual(self.calls(), ["exo-sature.jl"])

    def test_no_script_matches(self):
        self.script("def-tir.jl")
        _, error = self.verify("nothing")
        self.assertIn("no script of code/checks contains 'nothing'", error)
        self.assertEqual(self.calls(), [])

    def test_no_folder_is_not_an_error(self):
        said, error = self.verify()
        self.assertIsNone(error)
        self.assertIn("no checks (code/checks)", said)

    def test_the_older_name_of_the_folder_is_refused_with_what_to_do(self):
        self.script("def-tir.jl", folder="code/verifications")
        _, error = self.verify()
        self.assertIn("code/verifications", error)
        self.assertIn("git mv code/verifications code/checks", error)
        self.assertEqual(self.calls(), [])

    def test_the_older_name_is_refused_even_next_to_the_new_folder(self):
        self.script("def-tir.jl")
        self.script("exo-sature.jl", folder="code/verifications")
        _, error = self.verify()
        self.assertIn("git mv", error)
        self.assertEqual(self.calls(), [])

    def test_the_shared_file_is_not_run(self):
        self.script("common.jl", "FAIL")
        self.script("def-tir.jl")
        said, error = self.verify()
        self.assertIsNone(error)
        self.assertEqual(self.calls(), ["def-tir.jl"])
        self.assertNotIn("common", said)

    def test_a_name_that_is_not_a_label_is_reported_but_does_not_fail(self):
        self.script("def-tir.jl")
        self.script("essai.jl")
        said, error = self.verify()
        self.assertIsNone(error)
        self.assertIn("essai.jl is not the label of a statement or a section", said)
        self.assertNotIn("def-tir.jl is not", said)
        self.assertEqual(sorted(self.calls()), ["def-tir.jl", "essai.jl"])  # it runs all the same

    def test_a_label_is_read_in_braces_only(self):
        self.assertEqual(verify.labels(self.root),
                         {"sec:suite", "def:tir", "exo:sature"})  # not thm:not-a-label

    def test_a_package_is_installed_first_and_used(self):
        self.script("def-tir.jl")
        self.script("Project.toml")
        self.assertIsNone(self.verify()[1])
        self.assertIn("Pkg.instantiate()", self.calls()[0])
        self.assertEqual(self.calls()[1], "--project=. def-tir.jl")

    def test_no_package_to_install_without_a_project(self):
        self.script("def-tir.jl")
        self.verify()
        self.assertEqual(self.calls(), ["def-tir.jl"])

    def test_julia_off_in_build_toml_does_not_silence_it(self):
        (self.root / "build.toml").write_text(
            "schema = 1\n[steps]\nlean = false\njulia = false\n[checks]\npersonal-data = true\n")
        self.script("def-tir.jl")
        self.assertIsNone(self.verify()[1])
        self.assertEqual(self.calls(), ["def-tir.jl"])

    def test_the_command_is_checks_and_takes_a_word(self):
        with mock.patch.object(verify, "run") as run:
            build.run_command(argparse.Namespace(command="checks", word="tir"))
        run.assert_called_once_with("tir")

    def test_there_is_no_command_verify(self):
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build.main(["verify"]), 2)


if __name__ == "__main__":
    unittest.main()
