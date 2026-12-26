"""./build lean on a real Lean project (tests/lean, without Mathlib): what lean/query.lean reads.

It needs the toolchain of tests/lean/lean-toolchain, already installed: it is skipped otherwise,
and never downloads one. The CI has a job for it, which refuses to skip (OCOTS_NEED_LEAN).
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import host  # noqa: E402
import lean_library  # noqa: E402
import reproduce  # noqa: E402

PROJECT = Path(__file__).parent / "lean"


def toolchain_installed() -> bool:
    if os.environ.get("OCOTS_NEED_LEAN"):
        return True
    if not (shutil.which("lake") and shutil.which("elan")):
        return False
    installed = subprocess.run(["elan", "toolchain", "list"], capture_output=True, text=True,
                               check=False).stdout
    return (PROJECT / "lean-toolchain").read_text().strip() in installed


@unittest.skipUnless(toolchain_installed(), "the Lean toolchain of tests/lean is not installed")
class TestLeanProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="ocots-lean-")).resolve()
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)
        shutil.copytree(PROJECT, cls.root / "lean")
        shutil.copytree(host.ENGINE / "lean", cls.root / "tools/lean")
        (cls.root / "build.toml").write_text(
            "schema = 1\n[steps]\nlean = true\njulia = false\n[checks]\npersonal-data = true\n")
        cls.status_file = cls.root / "out/status.json"
        for module, name, value in (
                (host, "ROOT", cls.root),
                (lean_library, "LEAN", cls.root / "lean"),
                (lean_library, "LEAN_STATUS", cls.status_file),
                (lean_library, "LEAN_STORE", cls.root / "store")):
            p = mock.patch.object(module, name, value)
            p.start()
            cls.addClassCleanup(p.stop)
        with contextlib.redirect_stdout(io.StringIO()):
            lean_library.lean_status()
        cls.status = json.loads(cls.status_file.read_text())

    def parts(self, name):
        d = self.status["declarations"][f"Hard.{name}"]
        self.assertEqual(d["statement"] + d["proof"], d["code"])
        return d["statement"], d["proof"]

    def test_the_declarations(self):
        self.assertEqual({n.removeprefix("Hard.") for n in self.status["declarations"]},
                         {"double", "default_value", "local_notation", "by_cases_on", "in_open",
                          "unicodé"})
        self.assertEqual(self.status["mathlib"], "")

    def test_a_definition_is_not_cut(self):
        d = self.status["declarations"]["Hard.double"]
        self.assertEqual(d["kind"], "def")
        self.assertIn("n + n", d["code"])
        self.assertNotIn("statement", d)

    def test_the_first_sign_is_not_always_the_right_one(self):
        statement, proof = self.parts("default_value")
        self.assertTrue(statement.endswith("(h : let m := n; m = 1) : n = 1"), statement)
        self.assertEqual(proof, " := by\n  exact h")

    def test_a_local_notation(self):
        self.assertTrue(self.parts("local_notation")[0].endswith(": three = 3"))

    def test_equations(self):
        self.assertTrue(self.parts("by_cases_on")[1].lstrip().startswith("| 0 =>"))

    def test_open_in_and_characters_outside_the_basic_plane(self):
        self.assertTrue(self.parts("in_open")[0].endswith("succ 0 = 1"))
        self.assertEqual(self.parts("unicodé"), ("theorem unicodé (𝓧 : Type) (x : 𝓧) : x = x",
                                                 " := rfl"))

    def check(self, *names: str) -> tuple[int, str]:
        """reproduction/check.lean, as a reader runs it, for these declarations."""
        (self.root / "reproduction").mkdir(exist_ok=True)
        (self.root / "reproduction/check.lean").write_text(reproduce.check_file(
            [{"declarations": [{"name": n, "module": "Hard.Statements"} for n in names]}]))
        r = subprocess.run(["lake", "env", "lean", "../reproduction/check.lean"],
                           cwd=self.root / "lean", capture_output=True, text=True, check=False)
        return r.returncode, r.stdout + r.stderr

    def test_the_file_that_a_reader_runs(self):
        code, out = self.check("Hard.by_cases_on", "Hard.unicodé")
        self.assertEqual(code, 0, out)
        self.assertIn("Hard.unicodé: complete, axioms []", out)

    def test_the_file_that_a_reader_runs_refuses_a_missing_declaration(self):
        code, out = self.check("Hard.by_cases_on", "Hard.absent")
        self.assertNotEqual(code, 0)
        self.assertIn("Hard.absent: this declaration does not exist", out)

    def test_the_file_that_a_reader_runs_refuses_a_sorry(self):
        (self.root / "reproduction").mkdir(exist_ok=True)
        text = reproduce.check_file([{"declarations": [
            {"name": "unfinished", "module": "Hard.Statements"}]}])
        text = text.replace("open Lean Elab Command", "theorem unfinished : 1 = 2 := sorry\n"
                                                      "open Lean Elab Command")
        (self.root / "reproduction/sorry.lean").write_text(text)
        r = subprocess.run(["lake", "env", "lean", "../reproduction/sorry.lean"],
                           cwd=self.root / "lean", capture_output=True, text=True, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unfinished: uses [sorryAx]", r.stdout)

    def test_it_is_done_again_only_when_a_source_changes(self):
        with mock.patch.object(host, "run") as run:
            lean_library.lean_status()
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
