"""Tests of bin/test: on a tiny engine, it passes when all passes, and fails otherwise."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1] / "test"
CASE = "import unittest\n\nclass T(unittest.TestCase):\n    def test_it(self):\n        "


class TestRunner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine = Path(tmp.name) / "engine"
        self.write("assembler/tests/__init__.py", "")
        self.write("assembler/tests/test_a.py", CASE + "pass\n")
        self.write("tests/__init__.py", "")
        # the module sees the host: the engine in tools/, the course beside
        self.write("tests/test_b.py", CASE + "from pathlib import Path\n"
                   "        root = Path(__file__).resolve().parents[2]\n"
                   "        self.assertTrue((root / 'content/c.qmd').exists())\n")
        self.write("tests/course/content/c.qmd", "")
        self.write("donnees_personnelles.py", "")
        self.write("build.py", "def assemble(edition): pass\n")
        for folder in ("render", "views", "docs"):
            self.write(f"{folder}/x", "")
        self.write("example/render/ocots-style/bin/ocots-style", "")
        (self.engine / "bin").mkdir()
        shutil.copy(RUNNER, self.engine / "bin/test")

    def write(self, path, text):
        target = self.engine / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def run_it(self, *args):
        return subprocess.run([sys.executable, str(self.engine / "bin/test"), *args], text=True,
                              capture_output=True, check=False)

    def test_all_passes(self):
        r = self.run_it()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("all passed", r.stdout)

    def test_a_failing_module(self):
        self.write("tests/test_bad.py", CASE + "self.fail('no')\n")
        r = self.run_it()
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAILED: tools/tests/test_bad", r.stdout)

    def test_personal_data(self):
        self.write("donnees_personnelles.py", "raise SystemExit(1)\n")
        r = self.run_it()
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAILED: personal data", r.stdout)

    def test_the_assembly(self):
        self.write("build.py", "def assemble(edition): raise SystemExit(1)\n")
        r = self.run_it()
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAILED: assembly of the example", r.stdout)

    def test_the_style_is_missing(self):
        (self.engine / "example/render/ocots-style/bin/ocots-style").unlink()
        r = self.run_it()
        self.assertEqual(r.returncode, 1)
        self.assertIn("git submodule update --init", r.stderr)

    def test_only_the_host(self):
        self.write("tests/test_bad.py", CASE + "self.fail('not run')\n")
        host = self.engine / "host"  # as in the CI: inside the checkout of the engine
        r = self.run_it("--host", str(host))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((host / "content/c.qmd").exists())
        self.assertTrue((host / "tools/build.py").exists())
        self.assertFalse((host / "tools/host").exists())

    def test_the_host_does_not_replace_a_folder(self):
        self.write("host/mine", "kept")
        r = self.run_it("--host", str(self.engine / "host"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("is not empty", r.stderr)
        self.assertEqual([f.name for f in (self.engine / "host").iterdir()], ["mine"])


if __name__ == "__main__":
    unittest.main()
