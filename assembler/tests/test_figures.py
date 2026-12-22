"""Tests of the figure conventions (assembler/figures.py), on temporary trees."""

import tempfile
import unittest
from pathlib import Path

from assembler.figures import figure_files, unused_files
from assembler.tree import AssemblyError


class TestFigures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for d in ("content/figures", "data", "code/experiments"):
            (self.root / d).mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text=""):
        (self.root / path).write_text(text)

    def test_everything_follows_from_the_label(self):
        self.write("content/figures/shape.tex",
                   r"\addplot table{shape.csv}; \pgfplotstableread{shape-points.csv}\t")
        self.write("data/shape.csv")
        self.write("data/shape-points.csv")
        self.write("code/experiments/shape.jl")
        self.write("content/figures/shape.ojs", 'FileAttachment("generated/data/shape.csv")')
        info = figure_files(self.root, "fig:shape")
        self.assertEqual(info["tex"], "content/figures/shape.tex")
        self.assertEqual(info["data"], ["data/shape-points.csv", "data/shape.csv"])
        self.assertEqual(info["scripts"], ["code/experiments/shape.jl"])
        self.assertEqual(info["ojs"], "content/figures/shape.ojs")
        self.assertEqual(unused_files(self.root, [info]), [])

    def test_a_formula_figure_has_no_data(self):
        self.write("content/figures/plain.tex", r"\addplot {x^2};")
        info = figure_files(self.root, "fig:plain")
        self.assertEqual((info["data"], info["scripts"]), ([], []))
        self.assertNotIn("ojs", info)

    def test_missing_files_are_errors(self):
        with self.assertRaisesRegex(AssemblyError, "no file content/figures/none.tex"):
            figure_files(self.root, "fig:none")
        self.write("content/figures/a.tex", r"\addplot table{a.csv};")
        with self.assertRaisesRegex(AssemblyError, "does not exist"):
            figure_files(self.root, "fig:a")
        self.write("data/a.csv")
        with self.assertRaisesRegex(AssemblyError, "no script"):
            figure_files(self.root, "fig:a")

    def test_the_interactive_version_reads_the_same_data(self):
        self.write("content/figures/b.tex", r"\addplot {x};")
        self.write("content/figures/b.ojs", 'FileAttachment("generated/data/other.csv")')
        with self.assertRaisesRegex(AssemblyError, "same data"):
            figure_files(self.root, "fig:b")

    def test_unused_files_are_reported(self):
        self.write("data/orphan.csv")
        self.write("code/experiments/common.jl")
        self.assertEqual(unused_files(self.root, []), ["data/orphan.csv is used by no figure"])


if __name__ == "__main__":
    unittest.main()
