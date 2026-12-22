"""Tests de tools/check_numbering.py, lancé comme une commande : un .aux et un numbering.json
écrits ici, dans un dossier temporaire."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "check_numbering.py"

ENTRIES = {
    "thm:a": {"kind": "theorem", "counter": "theorem", "number": "1.1.2", "file": "c.qmd"},
    "rem:b": {"kind": "remark", "counter": "remark", "number": "1.1.1", "file": "c.qmd"},
    "fig:c": {"kind": "figure", "counter": "figure", "number": "1.1", "file": "c.qmd"},
    "p:d": {"kind": "prose", "number": "", "file": "c.qmd"},
}
# les transparents du chapitre n'incluent que thm:a, fig:c et p:d
FILES = [{"file": "c.qmd", "kind": "section", "slides": "c.slides.qmd",
          "slides-bricks": ["thm:a", "fig:c", "p:d"]}]


def run(aux: str, *files: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "doc.aux").write_text(aux)
        (Path(tmp) / "numbering.json").write_text(
            json.dumps({"entries": ENTRIES, "files": FILES}))
        return subprocess.run([sys.executable, str(SCRIPT), "doc.aux", "numbering.json", *files],
                              cwd=tmp, capture_output=True, text=True, check=False)


class TestTransparents(unittest.TestCase):
    def test_les_numeros_du_poly(self):
        r = run("\\newlabel{thm:a}{{1.1.2}{3}}\n\\newlabel{fig:c}{{1.1}{4}}\n", "c.slides.qmd")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("(2 labels)", r.stdout)

    def test_un_numero_different(self):
        r = run("\\newlabel{thm:a}{{1}{3}}\n\\newlabel{fig:c}{{1.1}{4}}\n", "c.slides.qmd")
        self.assertEqual(r.returncode, 1)
        self.assertIn("thm:a: PDF 1, assembler 1.1.2", r.stderr)

    def test_une_brique_incluse_absente(self):
        r = run("\\newlabel{thm:a}{{1.1.2}{3}}\n", "c.slides.qmd")
        self.assertEqual(r.returncode, 1)
        self.assertIn("fig:c: not in the PDF", r.stderr)


class TestPoly(unittest.TestCase):
    def test_tout_le_chapitre(self):
        r = run("\\newlabel{thm:a}{{1.1.2}{3}}\n\\newlabel{fig:c}{{1.1}{4}}\n", "c.qmd")
        self.assertEqual(r.returncode, 1)  # rem:b manque : le poly a tout le chapitre
        self.assertIn("rem:b: not in the PDF", r.stderr)


if __name__ == "__main__":
    unittest.main()
