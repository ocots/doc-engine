"""The resources of the site (render/_quarto.yml, project: resources): a change of them alone
reaches the built site (ocourses/demo-course.dev#162)."""

import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import environments  # noqa: E402
import host  # noqa: E402
import report  # noqa: E402
import server  # noqa: E402
import site_resources  # noqa: E402

QUARTO_YML = """\
project:
  type: website
  resources:
    - /generated/
    # the activities
    - /activites/
    - "/kit/js/*.js"   # the scripts only
website:
  title: "x"
"""


class Repository(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.render = self.root / "render"
        self.write("_quarto.yml", QUARTO_YML)
        self.write("activites/quiz.js", "old")
        self.write("activites/quiz.html", "quiz")
        self.write("kit/js/ui.js", "ui")
        self.write("kit/js/notes.md", "notes")
        self.write("generated/figure.svg", "figure")
        for module, name, value in ((host, "ROOT", self.root), (host, "RENDER", self.render),
                                    (host, "INTERNAL", self.root / "out")):
            self.patch(module, name, value)

    def patch(self, module, name, value):
        patcher = mock.patch.object(module, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, rel: str, text: str) -> Path:
        path = self.render / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path


class TestBuiltSite(Repository):
    """build.build_site, with a fake Quarto that does with the resources what Quarto does: at
    every render, whatever the page, it copies those that are newer than their copy."""

    PAGES = ("index.qmd", "chap-a.qmd", "td-1.qmd")

    def setUp(self):
        super().setUp()
        self.site = build.Site(review=False)
        self.rendered = []
        (self.root / "numbering.json").write_text('{"bricks": {}}')
        for page in self.PAGES:
            self.write(page, page)
        for module, name, value in (
                (host, "REPORT", report.Report("en")),
                (host, "course_languages", lambda: ("fr", ["en"])),
                (host, "language_code", lambda language: language or "fr"),
                (host, "documents", lambda *a: []),
                (host, "run", self.quarto),
                (build, "assemble", lambda *a: self.root),
                (build, "figures", lambda: None),
                (build, "site_pages", lambda docs: list(self.PAGES)),
                (build, "page_inputs", lambda page, *a: [self.render / page]),
                (build.search_index, "update", lambda *a: None),
                (environments, "instantiate", lambda *a: None),
                (environments, "page_doc", lambda *a: None),
                (environments, "quarto_env", lambda doc: {})):
            self.patch(module, name, value)
        self.build()
        self.assertEqual(self.rendered, list(self.PAGES))

    def quarto(self, cmd, **kwargs):
        self.rendered.append(cmd[2])
        self.command = cmd
        out = self.site.output
        out.mkdir(exist_ok=True)
        (out / cmd[2].replace(".qmd", ".html")).write_text("x")
        for pattern in ("activites/**/*", "generated/**/*", "kit/js/*.js"):
            for source in self.render.glob(pattern):
                copy = out / source.relative_to(self.render)
                if not copy.exists() or copy.stat().st_mtime < source.stat().st_mtime:
                    copy.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, copy)

    def build(self, full=False) -> str:
        self.rendered.clear()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            build.build_site(self.site, full)
        return out.getvalue()

    def copy(self, rel: str) -> Path:
        return self.site.output / rel

    def test_the_page_of_a_practical_work_in_python_gets_a_new_kernel(self):
        self.assertNotIn("--no-execute-daemon", self.command)
        self.patch(environments, "page_doc", lambda *a: {"folder": "tp/tp1", "proglang": "python"})
        self.build(full=True)
        self.assertIn("--no-execute-daemon", self.command)

    def test_without_a_change_nothing_is_rendered(self):
        self.assertIn("all up to date", self.build())
        self.assertEqual(self.rendered, [])

    def test_a_changed_resource(self):
        self.write("activites/quiz.js", "new")
        shown = self.build()
        self.assertEqual(self.copy("activites/quiz.js").read_text(), "new")
        self.assertEqual(len(self.rendered), 1)  # one page is enough
        self.assertIn("resource changed (render/activites/quiz.js)", shown)
        self.assertIn("all up to date", self.build())

    def test_a_changed_resource_with_an_older_date(self):
        os.utime(self.write("activites/quiz.js", "restored"), (0, 0))
        self.build()
        self.assertEqual(self.copy("activites/quiz.js").read_text(), "restored")

    def test_a_new_resource(self):
        self.write("activites/duel.js", "duel")
        self.build()
        self.assertEqual(self.copy("activites/duel.js").read_text(), "duel")

    def test_a_removed_resource_leaves_the_site(self):
        for full in (False, True):
            with self.subTest(full=full):
                self.write("activites/old.js", "old")
                self.build()
                self.assertTrue(self.copy("activites/old.js").exists())
                (self.render / "activites/old.js").unlink()
                self.build(full)
                self.assertFalse(self.copy("activites/old.js").exists())
                self.assertTrue(self.copy("activites/quiz.js").exists())

    def test_a_copy_left_by_an_older_engine_leaves_the_site(self):
        # nothing in the state says that it was a resource
        self.copy("activites/left.js").write_text("left")
        self.build()
        self.assertFalse(self.copy("activites/left.js").exists())

    def test_what_is_not_a_resource_stays(self):
        for rel in ("en/activites/quiz.js", "site_libs/x.js", "kit/js/notes.md"):
            self.copy(rel).parent.mkdir(parents=True, exist_ok=True)
            self.copy(rel).write_text("x")
        self.write("activites/quiz.js", "new")
        self.write("kit/js/notes.md", "changed")
        self.build()
        for rel in ("en/activites/quiz.js", "site_libs/x.js", "kit/js/notes.md"):
            self.assertEqual(self.copy(rel).read_text(), "x")

    def test_a_page_and_a_resource(self):
        self.write("td-1.qmd", "new")
        self.write("activites/quiz.js", "new")
        self.build()
        self.assertEqual(self.rendered, ["td-1.qmd"])  # it copies the resources too
        self.assertEqual(self.copy("activites/quiz.js").read_text(), "new")

    def test_a_failed_render_is_done_again(self):
        self.write("activites/quiz.js", "new")
        with mock.patch.object(host, "run", side_effect=host.BuildError("stopped")):
            with self.assertRaises(host.BuildError):
                self.build()
        self.build()
        self.assertEqual(self.copy("activites/quiz.js").read_text(), "new")


class TestDeclared(unittest.TestCase):
    """The patterns read in a Quarto project file."""

    def test_a_list(self):
        self.assertEqual(site_resources.declared(QUARTO_YML),
                         ["/generated/", "/activites/", "/kit/js/*.js"])

    def test_the_other_forms(self):
        for text, expected in (
                ("project:\n  resources: a.txt\n", ["a.txt"]),
                ("project:\n  resources: [a.txt, '/b/']  # two\n", ["a.txt", "/b/"]),
                ("project:\n  resources:\n  - /a/\n  type: website\n", ["/a/"]),
                ("project:\n  resources:\n    - /a/\n  render:\n    - x.qmd\n", ["/a/"]),
                ("project:\n  type: website\n", []),
                ("format:\n  resources:\n    - /a/\n", []),
                ("", [])):
            with self.subTest(text=text):
                self.assertEqual(site_resources.declared(text), expected)


class TestFiles(Repository):
    def names(self) -> list[str]:
        return [f.relative_to(self.render).as_posix() for f in site_resources.files()]

    def test_the_folders_and_the_patterns(self):
        self.assertEqual(self.names(), ["activites/quiz.html", "activites/quiz.js",
                                        "generated/figure.svg", "kit/js/ui.js"])

    def test_what_the_assembler_declares(self):
        self.write("_quarto-generated.yml", "project:\n  resources:\n    - /a/\n")
        self.write("a/1.html", "short address")
        self.assertIn("a/1.html", self.names())
        self.assertNotIn(self.render / "a/1.html", site_resources.watched())

    def test_an_exclusion_and_a_pattern_at_any_depth(self):
        self.write("_quarto.yml", 'project:\n  resources:\n    - "*.js"\n    - "!/kit/"\n')
        self.write("_site/x.js", "built")
        self.assertEqual(self.names(), ["activites/quiz.js"])


class TestServe(Repository):
    def test_the_resources_are_watched(self):
        seen = {Path(f).relative_to(self.render).as_posix() for f in server.snapshot()}
        self.assertLessEqual({"activites/quiz.js", "activites/quiz.html", "kit/js/ui.js"}, seen)

    def test_what_the_build_writes_is_not(self):
        # it would build again without end
        seen = {Path(f).relative_to(self.render).as_posix() for f in server.snapshot()}
        self.assertNotIn("generated/figure.svg", seen)


if __name__ == "__main__":
    unittest.main()
