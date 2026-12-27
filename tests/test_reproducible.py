"""Two builds of the same sources give the same files, byte for byte: the notebooks and the
archives (reproducible.py), the PDFs (render/templates/reproducible.tex)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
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

TEMPLATES = Path(__file__).resolve().parents[1] / "render/templates"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)


class TestNotebook(Case):
    def test_only_the_ids_change(self):
        path = self.dir / "tp.ipynb"
        cells = [{"cell_type": "markdown", "source": ["é"], "id": "3f2b"},
                 {"cell_type": "code", "source": ["1"], "id": "a07a"}]
        path.write_text(json.dumps({"cells": cells, "nbformat": 4}), encoding="utf-8")
        reproducible.number_cells(path)
        text = path.read_text(encoding="utf-8")
        self.assertEqual(json.loads(text), {"nbformat": 4, "cells": [
            {**cells[0], "id": "cell-1"}, {**cells[1], "id": "cell-2"}]})
        self.assertIn("é", text)


class TestArchive(Case):
    def zipped(self, parent: str, names: list[str], date: int, mode: int) -> Path:
        folder = self.dir / parent / "tp-1"
        for name in names:
            f = folder / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(name)
            f.chmod(mode)
            os.utime(f, (date, date))
        target = self.dir / f"{parent}.zip"
        reproducible.archive(folder, target)
        return target

    def test_the_same_files_give_the_same_archive(self):
        names = ["tp-1.ipynb", "data/b.txt", "data/a.txt"]
        one = self.zipped("one", names, 1_700_000_000, 0o644)
        two = self.zipped("two", names[::-1], 1_800_000_000, 0o600)
        self.assertEqual(one.read_bytes(), two.read_bytes())
        with zipfile.ZipFile(one) as z:
            self.assertEqual({n: z.read(n).decode() for n in z.namelist()},
                             {f"tp-1/{n}": n for n in names})


class TestPracticalWork(Case):
    def test_two_builds(self):
        """./build tp twice, with a fake Quarto that gives random ids as the real one does."""
        render, out, content = self.dir / "render", self.dir / "out", self.dir / "content"
        (render / build.SCRATCH).mkdir(parents=True)
        (content / "tp").mkdir(parents=True)
        (content / "macros.tex").write_text("")
        data = content / "tp/data.txt"
        data.write_text("x")

        def quarto(*_, **__):
            cell = {"cell_type": "code", "source": ["1"], "id": uuid.uuid4().hex}
            (render / build.SCRATCH / "tp.ipynb").write_text(json.dumps({"cells": [cell]}))

        def built(date: int) -> dict[str, bytes]:
            os.utime(data, (date, date))
            build.build_tp()
            return {f.relative_to(out).as_posix(): f.read_bytes()
                    for f in out.rglob("*") if f.is_file()}

        doc = {"name": "tp", "notebook": "tp", "format": "ipynb", "folder": "tp"}
        with (mock.patch.object(host, "ROOT", self.dir), mock.patch.object(host, "RENDER", render),
              mock.patch.object(host, "tp_dir", return_value=out),
              mock.patch.object(host, "documents", return_value=[doc]),
              mock.patch.object(host, "run", quarto), mock.patch.object(host, "REPORT"),
              mock.patch.object(build, "part"), mock.patch.object(build, "assemble"),
              mock.patch.object(environments, "quarto_julia"),
              mock.patch.object(environments, "quarto_env", return_value={})):
            first = built(1_700_000_000)
            self.assertEqual(sorted(first), ["tp.zip", "tp/data.txt", "tp/tp.ipynb"])
            self.assertEqual(built(1_800_000_000), first)


class TestPdf(Case):
    def test_every_template_reads_the_file(self):
        for template in TEMPLATES.glob("*.latex"):
            self.assertIn("\\input{reproducible.tex}", template.read_text(), template.name)

    @unittest.skipUnless(shutil.which("pdflatex"), "pdflatex is not installed")
    def test_two_compilations_at_two_dates(self):
        shutil.copy(TEMPLATES / "reproducible.tex", self.dir)

        def compiled(preamble: str, date: int) -> bytes:
            (self.dir / "a.tex").write_text(
                preamble + "\\documentclass{article}\\begin{document}a\\end{document}")
            subprocess.run(["pdflatex", "-interaction=batchmode", "a.tex"], cwd=self.dir,
                           check=True, capture_output=True,
                           env={**os.environ, "SOURCE_DATE_EPOCH": str(date)})
            return (self.dir / "a.pdf").read_bytes()

        self.assertNotEqual(compiled("", 1), compiled("", 2), "pdfTeX writes the date")
        ours = "\\input{reproducible.tex}"
        self.assertEqual(compiled(ours, 1), compiled(ours, 2))


if __name__ == "__main__":
    unittest.main()
