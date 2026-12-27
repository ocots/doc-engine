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
        self.write("tests/course/content/metadata.toml", "")
        self.write("donnees_personnelles.py", "")
        self.write("build.py", "def assemble(edition): pass\n")
        for folder in ("render", "views", "docs"):
            self.write(f"{folder}/x", "")
        self.write("example/render/ocots-style/bin/ocots-style", "")
        self.write("example/content/shared.qmd", "")
        self.write("kinds/course/content/td.qmd", "")
        self.write("kinds/document/AGENTS.md", "")
        (self.engine / "bin").mkdir()
        for name in ("test", "starting_point.py"):
            shutil.copy(RUNNER.with_name(name), self.engine / "bin" / name)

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
        self.assertIn("FAILED: personal data of the example (course)", r.stdout)

    def test_the_assembly(self):
        self.write("build.py", "def assemble(edition): raise SystemExit(1)\n")
        r = self.run_it()
        self.assertEqual(r.returncode, 1)
        self.assertIn("assembly of the example (course)", r.stdout)
        self.assertIn("assembly of the example (document)", r.stdout)

    def test_a_kind_that_does_not_assemble(self):
        self.write("build.py", "from pathlib import Path\n"
                   "def assemble(edition):\n"
                   "    raise SystemExit(Path('AGENTS.md').exists())\n")
        r = self.run_it()
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAILED: assembly of the example (document)\n", r.stdout)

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
        # the course of the tests, and nothing of the example
        self.assertEqual({f.name for f in (host / "content").iterdir()},
                         {"c.qmd", "metadata.toml"})

    def test_the_host_of_a_kind(self):
        for kind, files, agents in (("course", ["shared.qmd", "td.qmd"], False),
                                    ("document", ["shared.qmd"], True)):
            with self.subTest(kind):
                host = self.engine / kind
                r = self.run_it("--host", str(host), "--kind", kind)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(sorted(f.name for f in (host / "content").iterdir()), files)
                self.assertEqual((host / "AGENTS.md").exists(), agents)

    def test_a_kind_without_a_host_or_unknown(self):
        for args in (("--kind", "course"),
                     ("--host", str(self.engine / "host"), "--kind", "novel")):
            with self.subTest(args):
                self.assertEqual(self.run_it(*args).returncode, 2)
                self.assertFalse((self.engine / "host").exists())

    def test_the_host_does_not_replace_a_folder(self):
        self.write("host/mine", "kept")
        r = self.run_it("--host", str(self.engine / "host"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("is not empty", r.stderr)
        self.assertEqual([f.name for f in (self.engine / "host").iterdir()], ["mine"])


if __name__ == "__main__":
    unittest.main()
