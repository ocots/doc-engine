"""Tests of build.toml (settings.py): what it accepts, and each thing it must refuse."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402

GOOD = """schema = 1
[steps]
lean = false
julia = false
[checks]
personal-data = true
"""


class TestSettings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def load(self, text):
        (self.root / "build.toml").write_text(text)
        return settings.load(self.root)

    def refused(self, text):
        with self.assertRaises(settings.SettingsError) as e:
            self.load(text)
        return str(e.exception)

    def test_a_good_file(self):
        self.assertEqual(self.load(GOOD), settings.Settings(False, False, True))

    def test_a_step_with_its_folder(self):
        (self.root / "lean").mkdir()
        self.assertTrue(self.load(GOOD.replace("lean = false", "lean = true")).lean)

    def test_a_step_without_its_folder(self):
        self.assertIn("no folder lean/", self.refused(GOOD.replace("lean = false", "lean = true")))
        self.assertIn("no folder code/", self.refused(GOOD.replace("julia = false", "julia = true")))

    def test_no_file(self):
        with self.assertRaisesRegex(settings.SettingsError, "no file build.toml"):
            settings.load(self.root)

    def test_not_toml(self):
        self.assertIn("build.toml", self.refused("schema ="))

    def test_another_schema(self):
        for line in ("schema = 2", "schema = true", 'schema = "1"', ""):
            self.assertIn("reads schema = 1", self.refused(GOOD.replace("schema = 1", line)), line)

    def test_every_key_is_required(self):
        for line in ("lean = false\n", "julia = false\n", "personal-data = true\n"):
            self.assertIn("must be true or false", self.refused(GOOD.replace(line, "")), line)
        self.assertIn("[checks] personal-data", self.refused(GOOD.split("[checks]")[0]))

    def test_not_a_boolean(self):
        self.assertIn("personal-data must be true or false",
                      self.refused(GOOD.replace("personal-data = true", "personal-data = 1")))

    def test_unknown_names(self):
        self.assertIn("unknown: paths", self.refused(GOOD + "[paths]\n"))
        self.assertIn("[checks] unknown: typo", self.refused(GOOD + "typo = true\n"))

    def test_a_table_is_a_table(self):
        self.assertIn("checks must be a table", self.refused(
            "schema = 1\nchecks = true\n[steps]\nlean = false\njulia = false\n"))


if __name__ == "__main__":
    unittest.main()
