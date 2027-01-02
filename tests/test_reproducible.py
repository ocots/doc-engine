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
    KERNEL = {"name": "python3", "display_name": "Python 3 (ipykernel)", "language": "python"}

    def normalised(self, data: dict) -> tuple[dict, str]:
        path = self.dir / "tp.ipynb"
        path.write_text(json.dumps(data), encoding="utf-8")
        reproducible.normalise(path)
        text = path.read_text(encoding="utf-8")
        return json.loads(text), text

    def test_only_the_ids_change(self):
        cells = [{"cell_type": "markdown", "source": ["é"], "id": "3f2b"},
                 {"cell_type": "code", "source": ["1"], "id": "a07a"}]
        data, text = self.normalised({"cells": cells, "nbformat": 4})
        self.assertEqual(data, {"nbformat": 4, "cells": [
            {**cells[0], "id": "cell-1"}, {**cells[1], "id": "cell-2"}]})
        self.assertIn("é", text)

    def test_the_path_of_the_kernel_of_this_machine_is_left_out(self):
        here = {**self.KERNEL, "path": "/Users/someone/Library/Jupyter/kernels/python3"}
        data, _ = self.normalised({"cells": [], "metadata": {"kernelspec": here, "other": 1}})
        self.assertEqual(data["metadata"], {"kernelspec": self.KERNEL, "other": 1})

    def test_a_notebook_without_a_kernel_path_is_as_it_was(self):
        for metadata in ({"kernelspec": self.KERNEL, "language_info": {"name": "python"}},
                         {"language_info": {"name": "julia"}}, {}):
            with self.subTest(metadata):
                data, _ = self.normalised({"cells": [], "metadata": metadata})
                self.assertEqual(data["metadata"], metadata)
        self.assertNotIn("metadata", self.normalised({"cells": []})[0])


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
        """./build tp twice, with a fake Quarto that gives random ids as the real one does, and
        the kernel of the home folder of the machine, which is not the same on two machines."""
        render, out, content = self.dir / "render", self.dir / "out", self.dir / "content"
        (render / build.SCRATCH).mkdir(parents=True)
        (content / "tp").mkdir(parents=True)
        (content / "macros.tex").write_text("")
        data = content / "tp/data.txt"
        data.write_text("x")

        def quarto(*_, **__):
            cell = {"cell_type": "code", "source": ["1"], "id": uuid.uuid4().hex}
            kernel = {"name": "python3", "path": f"/Users/{uuid.uuid4().hex[:8]}/kernels/python3"}
            (render / build.SCRATCH / "tp.ipynb").write_text(
                json.dumps({"cells": [cell], "metadata": {"kernelspec": kernel}}))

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


class TestFilesOfAPracticalWork(Case):
    def built(self, proglang: str) -> tuple[list[str], list[dict]]:
        """./build tp on a folder with the files of both languages and the leftovers of a run,
        with a fake Quarto: the names in the archive, and the cells of the notebook."""
        render, out, content = self.dir / "render", self.dir / "out", self.dir / "content"
        (render / build.SCRATCH).mkdir(parents=True)
        (content / "tp/__pycache__").mkdir(parents=True)
        (content / "macros.tex").write_text("")
        (content / "metadata.toml").write_text('language = "fr"\nrepository = "o/c"\n')
        for name in ("outils.jl", "outils.py", "data.csv", "__pycache__/outils.pyc"):
            (content / "tp" / name).write_text("x")

        def quarto(*_, **__):
            (render / build.SCRATCH / "tp.ipynb").write_text(
                json.dumps({"cells": [{"cell_type": "code", "source": ["1"]}], "metadata": {}}))

        doc = {"name": "tp", "notebook": "tp", "format": "ipynb", "folder": "tp",
               "proglang": proglang}
        with (mock.patch.object(host, "ROOT", self.dir), mock.patch.object(host, "RENDER", render),
              mock.patch.object(host, "tp_dir", return_value=out),
              mock.patch.object(host, "documents", return_value=[doc]),
              mock.patch.object(host, "run", quarto), mock.patch.object(host, "REPORT"),
              mock.patch.object(build, "part"), mock.patch.object(build, "assemble"),
              mock.patch.object(environments, "quarto_julia"),
              mock.patch.object(environments, "quarto_options", return_value=[]),
              mock.patch.object(environments, "quarto_env", return_value={})):
            build.build_tp()
        with zipfile.ZipFile(out / "tp.zip") as z:
            return z.namelist(), json.loads(z.read("tp/tp.ipynb"))["cells"]

    def test_julia(self):
        names, cells = self.built("julia")
        self.assertEqual(names, ["tp/data.csv", "tp/outils.jl", "tp/tp.ipynb"])
        first = "".join(cells[0]["source"])
        self.assertIn('for name in ["data.csv", "outils.jl"]', first)
        self.assertIn("https://raw.githubusercontent.com/o/c/main/tp/tp/", first)
        self.assertEqual([c["id"] for c in cells], ["cell-1", "cell-2"])

    def test_python(self):
        names, cells = self.built("python")
        self.assertEqual(names, ["tp/data.csv", "tp/outils.py", "tp/tp.ipynb"])
        first = "".join(cells[0]["source"])
        self.assertIn('for name in ["data.csv", "outils.py"]', first)
        compile(first, "cell", "exec")
        exec(first, {})  # outside Colab the cell does nothing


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
