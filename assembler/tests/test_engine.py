"""Tests of what the engine gives to a repository: its installed files, its default views."""

import tempfile
import unittest
from pathlib import Path

from assembler import engine

SOURCE = engine.ENGINE / "render"


def contents(folder: Path) -> dict:
    return {f.relative_to(folder).as_posix(): f.read_bytes()
            for f in folder.rglob("*") if f.is_file() and f.name != ".DS_Store"}


class TestInstall(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.render = Path(tmp.name)
        engine.install(self.render)

    def test_the_same_files(self):
        self.assertIn("filters/ocots.lua", contents(SOURCE))
        self.assertIn("filters/ocots/state.lua", contents(SOURCE))  # a module of the filter
        self.assertEqual(contents(self.render / "engine"), contents(SOURCE))

    def test_a_changed_and_an_old_file(self):
        (self.render / "engine/filters/ocots.lua").write_text("edited by hand")
        (self.render / "engine/filters/old.lua").write_text("of an earlier version")
        (self.render / "mine.scss").write_text("of the repository")
        engine.install(self.render)
        self.assertEqual(contents(self.render / "engine"), contents(SOURCE))
        self.assertTrue((self.render / "mine.scss").exists())

    def test_the_same_file_is_not_written_again(self):
        file = self.render / "engine/filters/ocots.lua"
        before = file.stat().st_mtime_ns
        engine.install(self.render)
        self.assertEqual(file.stat().st_mtime_ns, before)


class TestViews(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def own(self, name):
        (self.root / "views").mkdir(exist_ok=True)
        file = self.root / f"views/{name}.toml"
        file.write_text('[view]\nformat = "latex"\n')
        return file

    def names(self, pdf="poly", kinds=()):
        return [f.stem for f in engine.view_files(self.root, pdf, set(kinds))]

    def test_only_the_documents_of_the_repository(self):
        self.assertEqual(self.names(), ["poly", "site", "slides"])
        self.assertEqual(self.names(kinds=["chapter", "td"]),
                         ["poly", "site", "slides", "td-corrige", "td"])
        self.assertEqual(self.names(kinds=["tp"]),
                         ["notebook-corrige", "notebook", "poly", "site", "slides"])

    def test_the_views_of_an_exam(self):
        self.assertEqual(self.names(kinds=["exam"]),
                         ["exam-corrige", "exam", "poly", "site", "slides"])

    def test_the_repository_replaces_and_adds(self):
        mine, other = self.own("site"), self.own("handout")
        files = engine.view_files(self.root, "poly", set())
        self.assertIn(mine, files)
        self.assertIn(other, files)
        self.assertEqual([f.stem for f in files], ["handout", "poly", "site", "slides"])

    def test_another_main_document(self):
        with self.assertRaisesRegex(ValueError, "no view views/memo.toml"):
            self.names(pdf="memo")
        self.own("memo")
        self.assertEqual(self.names(pdf="memo"), ["memo", "site", "slides"])


if __name__ == "__main__":
    unittest.main()
