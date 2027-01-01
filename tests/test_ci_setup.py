"""Tests of actions/setup: the tools that the CI installs for a repository (needs.py), and those
of the runner that it removes (free_disk.sh)."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

NEEDS = Path(__file__).resolve().parents[1] / "actions/setup/needs.py"
FREE_DISK = NEEDS.with_name("free_disk.sh")
ACTION = NEEDS.with_name("action.yml")
BUILD = """schema = 1
[steps]
lean = {lean}
julia = {julia}
[checks]
personal-data = true
"""


class TestNeeds(unittest.TestCase):
    """The script as the action runs it: its arguments, its exit code, the file of outputs."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "host"
        self.outputs = Path(tmp.name) / "outputs"
        self.write("content/metadata.toml", 'title = "T"\njulia = "1.10.11"\n')

    def write(self, path, text=""):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def settings(self, lean=False, julia=False):
        for on, folder in ((lean, "lean"), (julia, "code")):
            if on:
                (self.root / folder).mkdir()
        self.write("build.toml", BUILD.format(lean=str(lean).lower(), julia=str(julia).lower()))

    def run_it(self, practical_works="false", script=NEEDS):
        self.outputs.write_text("")
        return subprocess.run(
            [sys.executable, str(script), str(self.root), "--practical-works", practical_works],
            env={**os.environ, "GITHUB_OUTPUT": str(self.outputs)}, text=True,
            capture_output=True, check=False)

    def needs(self, practical_works="false", script=NEEDS):
        r = self.run_it(practical_works, script)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return dict(line.split("=", 1) for line in self.outputs.read_text().splitlines())

    def refused(self, practical_works="false"):
        r = self.run_it(practical_works)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.outputs.read_text(), "")
        self.assertTrue(r.stdout.startswith("::error::"), r.stdout)
        return r.stdout

    def test_neither_lean_nor_julia(self):
        self.settings()
        self.assertEqual(self.needs(), {"lean": "false", "lean-status": "", "julia": ""})

    def test_lean(self):
        self.settings(lean=True)
        found = self.needs()
        self.assertEqual((found["lean"], found["julia"]), ("true", ""))
        self.assertRegex(found["lean-status"], r"^lean-status-[0-9a-f]{64}$")

    def test_julia_with_the_version_of_the_metadata(self):
        self.settings(julia=True)
        self.assertEqual(self.needs(), {"lean": "false", "lean-status": "", "julia": "1.10.11"})

    def test_the_key_of_the_lean_status_changes_with_each_lean_source(self):
        self.settings(lean=True)
        for name in ("Course.lean", "lakefile.toml", "lean-toolchain", "lake-manifest.json"):
            self.write(f"lean/{name}", "before")
        self.write("tools/lean/query.lean", "before")
        keys = [self.needs()["lean-status"]]
        for path in ("lean/Course.lean", "lean/lakefile.toml", "lean/lean-toolchain",
                     "lean/lake-manifest.json", "tools/lean/query.lean", "lean/New.lean"):
            self.write(path, "after")
            keys.append(self.needs()["lean-status"])
        self.assertEqual(len(set(keys)), len(keys), keys)

    def test_the_key_of_the_lean_status_ignores_the_rest(self):
        self.settings(lean=True)
        self.write("lean/Course.lean", "theorem t : 1 = 1 := rfl")
        key = self.needs()["lean-status"]
        self.write("content/chapter.md", "text")
        self.write("lean/README.md", "text")
        self.write("lean/.lake/build/Course.lean", "built")
        # the same for the jobs with and without the practical works: they share the status
        self.assertEqual(self.needs("true")["lean-status"], key)

    def test_the_key_of_the_lean_status_changes_with_the_program_that_writes_it(self):
        """A new version of the engine must not read a status in the format of an older one."""
        self.settings(lean=True)
        engine = self.root.parent / "engine"
        ignore = shutil.ignore_patterns("__pycache__", ".git", "example", "kinds", "rules", "tests")
        shutil.copytree(NEEDS.parents[2], engine, ignore=ignore)
        script = engine / "actions/setup/needs.py"
        before = self.needs(script=script)["lean-status"]
        with (engine / "lean_library.py").open("a") as f:
            f.write("# changed\n")
        self.assertNotEqual(self.needs(script=script)["lean-status"], before)

    def test_a_practical_work_in_julia(self):
        self.settings()
        self.write("content/tp/tp1/Project.toml")
        self.assertEqual(self.needs("true")["julia"], "1.10.11")
        # only for the job that runs the practical works
        self.assertEqual(self.needs("false")["julia"], "")

    def test_a_practical_work_in_python_only(self):
        self.settings()
        self.write("content/tp/tp1/pyproject.toml")
        self.assertEqual(self.needs("true")["julia"], "")

    def test_julia_without_a_version(self):
        self.settings(julia=True)
        self.write("content/metadata.toml", 'title = "T"\n')
        self.assertIn('content/metadata.toml: no julia = "<version>"', self.refused())

    def test_a_version_that_is_not_text(self):
        self.settings(julia=True)
        self.write("content/metadata.toml", "julia = 1.10\n")
        self.assertIn('content/metadata.toml: no julia = "<version>"', self.refused())

    def test_no_build_toml(self):
        self.assertIn("no file build.toml", self.refused())

    def test_a_wrong_build_toml(self):
        self.write("build.toml", "schema = 1\n[steps]\nlean = false\n")
        self.assertIn("[steps] julia must be true or false", self.refused())

    def test_an_option_that_is_neither_true_nor_false(self):
        self.settings()
        r = self.run_it("yes")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--practical-works", r.stderr)


class TestCaches(unittest.TestCase):
    """What the action writes in the cache of GitHub, whose quota the whole repository shares."""

    def steps(self, uses):
        """The steps of action.yml that use this action, comments apart."""
        text = re.sub(r"^ *#.*\n", "", ACTION.read_text(), flags=re.MULTILINE)
        return [s for s in re.split(r"^    - ", text, flags=re.MULTILINE)[1:]
                if re.search(rf"uses: {re.escape(uses)}@", s)]

    def test_only_the_status_of_lean_is_kept(self):
        self.assertEqual(self.steps("julia-actions/cache"), [])
        caches = self.steps("actions/cache")
        self.assertEqual(len(caches), 1)
        self.assertIn("out/internal/lean/status.json", caches[0])

    def test_uv_keeps_nothing(self):
        """setup-uv writes a cache by default on a runner of GitHub."""
        uv = self.steps("astral-sh/setup-uv")
        self.assertEqual(len(uv), 1)
        self.assertRegex(uv[0], r'enable-cache: "false"')


class TestFreeDisk(unittest.TestCase):
    """The script on a temporary folder that stands for the disk of a runner."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for name in ("usr/share/dotnet", "usr/share/doc", "opt/hostedtoolcache/CodeQL",
                     "opt/hostedtoolcache/Python"):
            (self.root / name).mkdir(parents=True)
            (self.root / name / "file").write_text("x")
        # most of these tools belong to root: a fake sudo, which notes what it is asked
        fake = self.root / "bin/sudo"
        fake.parent.mkdir()
        fake.write_text(f'#!/bin/sh\necho "$*" >> "{self.root}/asked"\nexec "$@"\n')
        fake.chmod(0o755)

    def run_it(self, *args, runner="github-hosted", actions="true"):
        return subprocess.run(["bash", str(FREE_DISK), *args], text=True, capture_output=True,
                              env={**os.environ, "RUNNER_ENVIRONMENT": runner,
                                   "GITHUB_ACTIONS": actions,
                                   "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}"}, check=False)

    def left(self):
        return {f.parent.relative_to(self.root).as_posix() for f in self.root.rglob("file")}

    def test_only_the_listed_tools_are_removed(self):
        r = self.run_it(str(self.root))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.left(), {"usr/share/doc", "opt/hostedtoolcache/Python"})
        self.assertIn("removing /usr/share/dotnet", r.stdout)
        self.assertNotIn("android", r.stdout)  # not there: nothing to say
        self.assertEqual((self.root / "asked").read_text().splitlines(),
                         [f"rm -rf {self.root}/usr/share/dotnet",
                          f"rm -rf {self.root}/opt/hostedtoolcache/CodeQL"])

    def test_refused_on_another_machine(self):
        for runner in ("", "self-hosted"):
            r = self.run_it(str(self.root), runner=runner)
            self.assertEqual(r.returncode, 1)
            self.assertIn("only on a runner hosted by GitHub", r.stderr)
        self.assertEqual(self.run_it(str(self.root), actions="").returncode, 1)
        self.assertEqual(len(self.left()), 4)

    def test_the_real_disk_of_another_machine(self):
        """With the variables of GitHub set by mistake, / is still refused on a Mac, and on a
        Linux machine whose user is not the one of the runners. Here sudo removes nothing."""
        def fake(name, line):
            (self.root / "bin" / name).write_text(f"#!/bin/sh\n{line}\n")
            (self.root / "bin" / name).chmod(0o755)
        fake("sudo", f'echo "$*" >> "{self.root}/asked"')
        for system, user in (("Darwin", "runner"), ("Linux", "somebody")):
            fake("uname", f"echo {system}")
            fake("id", f"echo {user}")
            for root in ("/", "//", "/usr/.."):
                with self.subTest(system=system, user=user, root=root):
                    r = self.run_it(root)
                    self.assertEqual(r.returncode, 1)
                    self.assertIn("only on a runner hosted by GitHub", r.stderr)
        self.assertFalse((self.root / "asked").exists())

    def test_the_folder_is_required(self):
        self.assertNotEqual(self.run_it().returncode, 0)
        self.assertEqual(len(self.left()), 4)


if __name__ == "__main__":
    unittest.main()
