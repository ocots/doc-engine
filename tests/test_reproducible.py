"""Tests of reproducible.py: two builds of the same sources give the same files, byte for byte.

The PDF is a small one, compiled by pdflatex when it is installed; git is used for real, in a
temporary repository. The clock is not faked: the files get other dates by os.utime, and two
PDFs are compiled in two different seconds.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import environments  # noqa: E402
import host  # noqa: E402
import reproducible  # noqa: E402

DAY = 86400
COMMITTED = 1_700_000_000  # 2023-11-14 22:13:20 UTC


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def git(self, *args: str, date: int = COMMITTED) -> None:
        stamp = f"{date} +0100"
        subprocess.run(["git", "-c", "user.name=A", "-c", "user.email=a@example.org",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
                       cwd=self.dir, check=True, capture_output=True,
                       env={**os.environ, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp})


class TestSourceDate(Case):
    def test_the_last_commit_of_the_files_themselves(self):
        self.git("init", "-q")
        (self.dir / "a.qmd").write_text("a")
        self.git("add", ".")
        self.git("commit", "-qm", "a")
        (self.dir / "b.qmd").write_text("b")
        self.git("add", ".")
        self.git("commit", "-qm", "b", date=COMMITTED + DAY)
        self.assertEqual(reproducible.source_date(self.dir, ["a.qmd"]), COMMITTED)
        self.assertEqual(reproducible.source_date(self.dir, ["a.qmd", "b.qmd"]), COMMITTED + DAY)

    def test_without_a_commit(self):
        (self.dir / "a.qmd").write_text("a")
        self.assertIsNone(reproducible.source_date(self.dir, ["a.qmd"]), "not a repository")
        self.git("init", "-q")
        self.assertIsNone(reproducible.source_date(self.dir, ["a.qmd"]), "no commit yet")
        (self.dir / "b.qmd").write_text("b")
        self.git("add", "b.qmd")
        self.git("commit", "-qm", "b")
        self.assertIsNone(reproducible.source_date(self.dir, ["a.qmd"]), "a new file")

    def test_without_git(self):
        with mock.patch.dict(os.environ, PATH=str(self.dir)):
            self.assertIsNone(reproducible.source_date(self.dir, ["a.qmd"]))


class TestNotebook(Case):
    def stable(self, cells: list[dict]) -> list[str]:
        path = self.dir / "tp.ipynb"
        path.write_text(json.dumps({"cells": cells, "nbformat": 4, "nbformat_minor": 5}))
        reproducible.stable_notebook(path)
        self.text = path.read_text()
        return [c["id"] for c in json.loads(self.text)["cells"]]

    @staticmethod
    def cell(source: str, name: str, kind: str = "code") -> dict:
        return {"cell_type": kind, "metadata": {}, "source": [source], "id": name}

    def test_the_random_ids_are_gone(self):
        one = self.stable([self.cell("é = 1", "x1"), self.cell("# T", "x2", "markdown")])
        first = self.text
        two = self.stable([self.cell("é = 1", "y1"), self.cell("# T", "y2", "markdown")])
        self.assertEqual(one, two)
        self.assertEqual(first, self.text)
        self.assertIn("é", self.text)

    def test_the_ids_are_valid_and_unique(self):
        ids = self.stable([self.cell("f()", "a"), self.cell("f()", "b"), self.cell("f()", "c")])
        self.assertEqual(len(set(ids)), 3)
        for i in ids:
            self.assertRegex(i, r"^[a-zA-Z0-9_-]{1,64}$")  # nbformat 4.5

    def test_a_new_cell_leaves_the_others_as_they_were(self):
        before = self.stable([self.cell("a", "1"), self.cell("b", "2")])
        after = self.stable([self.cell("new", "0"), self.cell("a", "1"), self.cell("b", "2")])
        self.assertEqual(after[1:], before)

    def test_an_old_notebook_without_ids_does_not_get_any(self):
        path = self.dir / "old.ipynb"
        path.write_text(json.dumps({"cells": [{"cell_type": "code", "source": []}]}))
        reproducible.stable_notebook(path)
        self.assertNotIn("id", json.loads(path.read_text())["cells"][0])


class TestArchive(Case):
    def folder(self, parent: str, names: list[str], date: int) -> Path:
        folder = self.dir / parent / "tp-1"
        for name in names:
            f = folder / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(name)
            os.utime(f, (date, date))
        return folder

    def test_the_same_files_give_the_same_archive(self):
        names = ["tp-1.ipynb", "data/b.txt", "data/a.txt"]
        one, two = self.dir / "1.zip", self.dir / "2.zip"
        reproducible.archive(self.folder("x", names, COMMITTED + DAY), one, COMMITTED)
        reproducible.archive(self.folder("y", names[::-1], COMMITTED + 9 * DAY), two, COMMITTED)
        self.assertEqual(one.read_bytes(), two.read_bytes())
        with zipfile.ZipFile(one) as z:
            self.assertEqual(z.namelist(), ["tp-1/data/a.txt", "tp-1/data/b.txt", "tp-1/tp-1.ipynb"])
            self.assertEqual(z.read("tp-1/data/a.txt"), b"data/a.txt")
            self.assertEqual(z.infolist()[0].date_time, (2023, 11, 14, 22, 13, 20))

    def test_without_a_date(self):
        target = self.dir / "1.zip"
        reproducible.archive(self.folder("x", ["a"], COMMITTED), target, None)
        with zipfile.ZipFile(target) as z:
            self.assertEqual(z.infolist()[0].date_time, (1980, 1, 1, 0, 0, 0))

    def test_a_script_stays_executable(self):
        folder = self.folder("x", ["run.sh", "a.txt"], COMMITTED)
        (folder / "run.sh").chmod(0o700)
        (folder / "a.txt").chmod(0o600)
        reproducible.archive(folder, self.dir / "1.zip", None)
        with zipfile.ZipFile(self.dir / "1.zip") as z:
            modes = {i.filename: i.external_attr >> 16 & 0o777 for i in z.infolist()}
        self.assertEqual(modes, {"tp-1/a.txt": 0o644, "tp-1/run.sh": 0o755})


class TestPdf(Case):
    def test_the_environment(self):
        self.assertEqual(reproducible.pdf_env(COMMITTED), {"SOURCE_DATE_EPOCH": str(COMMITTED)})
        self.assertEqual(reproducible.pdf_env(None), {})

    @unittest.skipUnless(shutil.which("pdflatex"), "pdflatex is not installed")
    def test_two_compilations_give_the_same_pdf(self):
        (self.dir / "a.tex").write_text(
            "\\documentclass{article}\\begin{document}Bonjour\\end{document}")

        def compiled(env: dict) -> bytes:
            subprocess.run(["pdflatex", "-interaction=batchmode", "a.tex"], cwd=self.dir,
                           check=True, capture_output=True, env={**os.environ, **env})
            return (self.dir / "a.pdf").read_bytes()

        env = reproducible.pdf_env(COMMITTED)
        dated, clock = compiled(env), compiled({})
        time.sleep(1.1)
        self.assertEqual(compiled(env), dated)
        self.assertNotEqual(compiled({}), clock, "the clock alone changes the PDF")


class TestBuild(Case):
    """./build pdf and ./build tp, with a fake Quarto that does what the real one does: the
    date of the clock unless it is told another one, and random ids."""

    def setUp(self):
        super().setUp()
        self.render = self.dir / "render"
        (self.render / build.SCRATCH).mkdir(parents=True)
        (self.dir / "content/tp").mkdir(parents=True)
        for name in ("macros.tex", "a.qmd", "tp/tp.qmd", "tp/data.txt"):
            (self.dir / "content" / name).write_text("")
        self.git("init", "-q")
        self.git("add", "content")
        self.git("commit", "-qm", "content")

    def quarto(self, cmd, cwd=None, env=None, **_):
        name = Path(cmd[2]).stem
        if cmd[-1] == "pdf":
            (self.render / f"{name}.aux").write_text("")
            text = (env or {}).get("SOURCE_DATE_EPOCH", str(time.time_ns()))
        else:
            text = json.dumps({"cells": [{"cell_type": "code", "source": ["1"],
                                          "id": uuid.uuid4().hex}]})
        (self.render / build.SCRATCH / f"{name}.{cmd[-1]}").write_text(text)

    def built(self, command, doc: dict) -> dict[str, bytes]:
        out = self.dir / "out"
        with (mock.patch.object(host, "ROOT", self.dir),
              mock.patch.object(host, "RENDER", self.render),
              mock.patch.object(host, "pdf_dir", return_value=out),
              mock.patch.object(host, "tp_dir", return_value=out),
              mock.patch.object(host, "documents", return_value=[doc]),
              mock.patch.object(host, "run", self.quarto),
              mock.patch.object(host, "run_detail"), mock.patch.object(host, "REPORT"),
              mock.patch.object(build, "part"),
              mock.patch.object(build, "assemble", return_value=self.dir),
              mock.patch.object(environments, "quarto_julia"),
              mock.patch.object(environments, "quarto_env", return_value={})):
            command()
        files = {f.relative_to(out).as_posix(): f.read_bytes()
                 for f in out.rglob("*") if f.is_file()}
        shutil.rmtree(out)
        return files

    def test_a_pdf_has_the_date_of_its_sources(self):
        files = self.built(build.build_pdf, {"name": "a", "files": ["a.qmd"]})
        self.assertEqual(files, {"a.pdf": str(COMMITTED).encode()})

    def test_a_practical_work_twice(self):
        doc = {"name": "tp", "notebook": "tp", "format": "ipynb", "files": ["tp/tp.qmd"],
               "folder": "tp"}
        first = self.built(build.build_tp, doc)
        self.assertEqual(sorted(first), ["tp.zip", "tp/data.txt", "tp/tp.ipynb"])
        os.utime(self.dir / "content/tp/data.txt", (0, 0))
        self.assertEqual(self.built(build.build_tp, doc), first)


if __name__ == "__main__":
    unittest.main()
