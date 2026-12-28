"""Tests of the figure conventions (assembler/figures.py), on temporary trees."""

import tempfile
import unittest
from pathlib import Path

from assembler.figures import figure_files, unused_files
from assembler.outputs import shared_imports
from assembler.tree import AssemblyError


class TestSharedImports(unittest.TestCase):
    """Observable refuses a name imported twice in a page: "colours is defined more than once",
    and no figure of the page was shown."""

    def test_a_name_is_imported_once_in_a_page(self):
        first = 'import { animation, colours } from "./i.js"\na = 1'
        second = 'import { colours, scheme } from "./i.js"\nb = 2'
        self.assertEqual(shared_imports({"a.ojs": first, "b.ojs": second, "c.ojs": first}), {
            "a.ojs": first,
            "b.ojs": 'import { scheme } from "./i.js"\nb = 2',
            "c.ojs": "\na = 1"})

    def test_names_of_their_own_are_kept(self):
        codes = {"a.ojs": 'import {colours as x} from "./i.js"', "b.ojs": 'import {colours as y} from "./i.js"'}
        self.assertEqual(shared_imports(codes)["b.ojs"], 'import { colours as y } from "./i.js"')

    def test_one_name_for_two_things_is_refused(self):
        for other in ('import { scheme as colours } from "./i.js"', 'import { colours } from "./j.js"'):
            with self.assertRaisesRegex(AssemblyError, "b.ojs: .*colours.*a.ojs"):
                shared_imports({"a.ojs": 'import { colours } from "./i.js"', "b.ojs": other})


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
