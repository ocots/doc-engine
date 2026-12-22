"""Tests of the license of the content (assembler/license.py, issue #106)."""

import tempfile
import tomllib
import unittest
from pathlib import Path

from assembler.license import License, load

ROOT = Path(__file__).resolve().parents[3]
URL = "https://creativecommons.org/licenses/by/4.0/"
META = {"license": {"name": "CC BY 4.0", "url": URL}}


class TestLicense(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "LICENSE.md").write_text(f"[CC BY 4.0]({URL})\n")

    def refused(self, meta: dict) -> str:
        with self.assertRaises(ValueError) as err:
            load(self.root, meta)
        return str(err.exception)

    def test_a_course_with_a_license(self):
        self.assertEqual(load(self.root, META), License("CC BY 4.0", URL))

    def test_a_course_without_one(self):
        self.assertIsNone(load(self.root, {}))

    def test_an_incomplete_license(self):
        self.assertIn("no url", self.refused({"license": {"name": "CC BY 4.0"}}))
        self.assertIn("no name", self.refused({"license": {"name": " ", "url": URL}}))
        self.assertIn("must be a table", self.refused({"license": "CC BY 4.0"}))
        self.assertIn("https://", self.refused(
            {"license": {"name": "CC BY 4.0", "url": "javascript:alert(1)"}}))

    def test_the_file_states_the_same_license(self):
        (self.root / "LICENSE.md").write_text("CC BY-SA 4.0\n")
        self.assertIn("does not state the license", self.refused(META))
        (self.root / "LICENSE.md").unlink()
        self.assertIn("no file LICENSE.md", self.refused(META))

    def test_the_element_is_escaped(self):
        self.assertEqual(License('a "b" & c', "https://x.org/?a=1&b=2").link(),
                         '<link rel="license" href="https://x.org/?a=1&amp;b=2" '
                         'title="a &quot;b&quot; &amp; c">')

    def test_this_course(self):
        meta = tomllib.loads((ROOT / "content/metadata.toml").read_text())
        self.assertEqual(load(ROOT, meta).name, "CC BY 4.0")


if __name__ == "__main__":
    unittest.main()
