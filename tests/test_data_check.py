"""Tests of ./build data --check (data_check.py): data/ against the scripts that write it.

Julia is replaced by a small program at the head of the PATH, which runs the script as Python
from the folder where it is called.
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import build  # noqa: E402
import data_check  # noqa: E402
import host  # noqa: E402

FAKE_JULIA = f"""#!{sys.executable}
import sys
if "-e" not in sys.argv:
    exec(open(sys.argv[-1]).read())
"""
TABLE = "x,y,name\n0,1.0,a\n1,0.5,b\n2,0.25,c\n"
WRITE = "open('../../data/{name}.csv', 'w').write({text!r})\n"


class TestDataCheck(unittest.TestCase):
    """A script `suite` that writes the table of data/suite.csv, then one thing changed."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.write("bin/julia", FAKE_JULIA)
        (self.root / "bin/julia").chmod(0o755)
        self.write("build.toml", "schema = 1\n[steps]\nlean = false\njulia = false\n"
                                 "[checks]\npersonal-data = true\n")
        self.write("data/suite.csv", TABLE)
        self.script("suite", TABLE)
        for name, value in (
                ("ROOT", self.root), ("FAILURE_LOG", self.root / "failure.log"),
                ("ENV", {**os.environ, "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}"})):
            p = mock.patch.object(host, name, value)
            p.start()
            self.addCleanup(p.stop)

    def write(self, path, text=""):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def script(self, name, text):
        self.write(f"code/experiments/{name}.jl", WRITE.format(name=name, text=text))

    def check(self, code=0):
        """What ./build data --check says; data/ is the same after it."""
        before = data_check.state(self.root / "data")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(build.main(["data", "--check"]), code, out.getvalue())
        self.assertEqual(data_check.state(self.root / "data"), before)
        return out.getvalue()

    def test_the_same_data(self):
        self.assertIn("1 table matches", self.check())

    def test_a_changed_value(self):
        self.write("data/suite.csv", TABLE.replace("0.25", "0.26"))
        said = self.check(1)
        self.assertIn("data/suite.csv: column y: 1 different", said)
        self.assertIn("row 3: 0.26, the script writes 0.25 (0.01)", said)

    def test_the_largest_difference_of_each_column(self):
        self.write("data/suite.csv", "x,y,name\n0,1.1,a\n1,0.9,b\n7,0.25,c\n")
        said = self.check(1)
        self.assertIn("column x: 1 different, the most on row 3: 7", said)
        self.assertIn("column y: 2 different, the most on row 2: 0.9", said)

    def test_below_and_above_the_default_tolerance(self):
        self.write("data/suite.csv", TABLE.replace("0.25", "0.250000000001"))
        self.check()
        self.write("data/suite.csv", TABLE.replace("0.25", "0.25000001"))
        self.check(1)

    def test_rounding_near_zero(self):
        self.write("data/suite.csv", TABLE.replace("0,1.0", "1e-16,1.0"))
        self.check()

    def test_the_same_number_written_otherwise(self):
        self.write("data/suite.csv", TABLE.replace("0.25", "2.5e-1"))
        self.check()

    def test_a_missing_value_and_nan(self):
        self.script("suite", TABLE.replace("0.25", "NaN"))
        self.assertIn("0.25, the script writes NaN", self.check(1))
        self.write("data/suite.csv", TABLE.replace("0.25", "NaN"))
        self.check()
        self.write("data/suite.csv", TABLE.replace("0.25", ""))
        self.assertIn('"", the script writes NaN', self.check(1))

    def test_a_changed_text(self):
        self.write("data/suite.csv", TABLE.replace(",c", ",d"))
        self.assertIn("column name: 1 different, the most on row 3: d", self.check(1))

    def test_a_column_or_a_row_more(self):
        self.write("data/suite.csv", TABLE.replace("name", "label"))
        self.assertIn("the columns are x, y, label", self.check(1))
        self.write("data/suite.csv", TABLE + "3,0.125,d\n")
        self.assertIn("4 rows, the script writes 3", self.check(1))

    def test_a_table_without_a_header(self):
        self.write("data/suite.csv", "0 1\n1 2\n")
        self.script("suite", "0 1\n1 3\n")
        self.assertIn("column 2: 1 different, the most on row 2", self.check(1))

    def test_the_comments_are_not_data(self):
        self.write("data/suite.csv", "# 2026-01-01\n" + TABLE)
        self.check()

    def test_the_tolerance_of_a_sidecar(self):
        self.write("data/suite.csv", TABLE.replace("0.25", "0.251"))
        self.write("data/suite.toml", 'source = "x"\n')
        self.check(1)
        self.write("data/suite.toml", "[check]\nrtol = 1e-2\n")
        self.check()

    def test_a_wrong_sidecar(self):
        for text in ("[check]\ntol = 1\n", "[check]\nrtol = -1\n", "[check]\nrtol = true\n",
                     '[check]\natol = "1"\n', "[check]\nrtol = 1\n", "[check]\natol = inf\n",
                     "check = 1\n", "[check\n"):
            with self.subTest(text):
                self.write("data/suite.toml", text)
                self.assertIn("data/suite.toml", self.check(1))

    def test_a_script_that_would_lose_the_tolerance(self):
        self.write("data/suite.toml", "[check]\nrtol = 1e-2\n")
        script = self.root / "code/experiments/suite.jl"
        script.write_text(script.read_text() + "open('../../data/suite.toml', 'w').write('')\n")
        self.assertIn("would change the tolerance", self.check())

    def test_a_file_without_a_script_and_a_new_one(self):
        self.write("data/old.csv", TABLE)
        self.script("new", TABLE)
        said = self.check(1)
        self.assertIn("data/old.csv: no script writes it", said)
        self.assertIn("data/new.csv: a script writes it, and it is not in data/", said)

    def test_a_script_that_fails(self):
        self.write("data/other.csv", TABLE)
        self.script("other", TABLE.replace("0.25", "0.3"))
        self.write("code/experiments/suite.jl", "raise SystemExit('no convergence')")
        said = self.check(1)
        self.assertIn("code/experiments/suite.jl failed", said)
        self.assertIn("no convergence", said)
        self.assertNotIn("data/suite.csv", said)  # its table is not said missing as well
        self.assertIn("data/other.csv: column y", said)  # the others still run

    def test_a_script_that_writes_in_the_repository(self):
        target = self.root / "data/suite.csv"
        self.write("code/experiments/suite.jl", f"open({str(target)!r}, 'w').write('x')")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(build.main(["data", "--check"]), 1)
        self.assertIn("data/suite.csv: a script changed it in the repository", out.getvalue())

    def test_a_shared_file_is_not_run(self):
        self.write("code/experiments/common.jl", "raise SystemExit('run')")
        self.check()

    def test_without_julia(self):
        with mock.patch.dict(host.ENV, {"PATH": str(self.root)}):
            self.assertIn("julia is not installed", self.check(1))


if __name__ == "__main__":
    unittest.main()
