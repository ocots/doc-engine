"""What ./build says: its parts, the warnings given once, the submodules, the end."""

import ast
import contextlib
import io
import json
import string
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import build  # noqa: E402
import report  # noqa: E402

UNTRANSLATED = {"text": "en: content/a.md is not translated", "untranslated": "en",
                "file": "content/a.md"}


def said(action) -> str:
    """What an action prints, on both streams, without colour (not a terminal)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        action()
    return out.getvalue()


def messages() -> set[str]:
    """Every literal text given to tr(), and the titles given to part() and results()."""
    found = set()
    for name in ("build.py", "report.py"):
        for node in ast.walk(ast.parse((TOOLS / name).read_text())):
            if isinstance(node, ast.Call):
                called = getattr(node.func, "id", getattr(node.func, "attr", ""))
                if called in ("tr", "part") and node.args:
                    found |= {n.value for n in ast.walk(node.args[0])
                              if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    return found | {"PDF", "Notebooks", "Public site", "Review site", "Slides"}


def fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


class TestTranslations(unittest.TestCase):
    def test_every_message_is_translated(self):
        for language, texts in report.TRANSLATIONS.items():
            self.assertEqual(messages() ^ set(texts), set(), language)

    def test_a_translation_has_the_same_values(self):
        for texts in report.TRANSLATIONS.values():
            for text, translated in texts.items():
                self.assertEqual(fields(text), fields(translated), text)

    def test_another_language_is_in_english(self):
        self.assertEqual(report.Report("de").tr("Notebooks"), "Notebooks")


class TestReport(unittest.TestCase):
    def setUp(self):
        self.report = report.Report("fr")

    def test_a_part_and_its_results(self):
        def action():
            self.report.part("Public site", "en")
            self.report.result("13 pages refaites", 31.4)
        self.assertEqual(said(action).split(), "Site public · anglais ✓ 13 pages refaites 31 s".split())

    def test_durations(self):
        for seconds, shown in ((0.2, "moins de 1 s"), (17.4, "17 s"), (59.7, "1 min 00 s"),
                               (281, "4 min 41 s")):
            self.assertEqual(self.report.duration(seconds), shown)

    def test_a_warning_is_given_once_and_grouped(self):
        def action():
            for _ in range(4):  # the four assemblies of a build
                self.report.warn([UNTRANSLATED, {"text": "autre"}])
            self.report.done([("Public site", "./build serve site")])
        self.assertEqual(said(action).splitlines(), [
            "", "⚠ 2 avertissements", "  Sans traduction en anglais :", "    content/a.md",
            "  autre", "", "✓ Terminé en moins de 1 s", "  Site public  ./build serve site"])

    def test_no_warning(self):
        self.assertNotIn("⚠", said(lambda: self.report.done([])))

    def test_a_rebuild_gives_the_new_warnings_only(self):
        self.report.warn([UNTRANSLATED])
        said(self.report.give_warnings)
        self.report.restart()
        self.report.warn([UNTRANSLATED, {"text": "nouveau"}])
        shown = said(self.report.give_warnings)
        self.assertIn("1 avertissement\n  nouveau", shown)
        self.assertNotIn("content/a.md", shown)
        # corrected, then back: given again
        self.report.restart()
        said(self.report.give_warnings)
        self.report.restart()
        self.report.warn([UNTRANSLATED])
        self.assertIn("content/a.md", said(self.report.give_warnings))

    def test_a_rebuild_that_stops_forgets_no_warning(self):
        self.report.warn([UNTRANSLATED])
        said(self.report.give_warnings)
        self.report.restart()  # an error in a source: the assembler stops before its warnings
        said(lambda: self.report.give_warnings(stopped=True))
        self.report.restart()
        self.report.warn([UNTRANSLATED])
        self.assertEqual(said(self.report.give_warnings), "")

    def test_a_compact_part_without_result_says_nothing(self):
        self.report.compact = True
        self.assertEqual(said(lambda: self.report.part("Public site", "en")), "")
        self.assertIn("Site public · anglais", said(lambda: self.report.result("x")))

    def test_details_need_verbose(self):
        self.assertEqual(said(lambda: self.report.detail("x")), "")
        self.report.verbose = True
        self.assertIn("x", said(lambda: self.report.detail("x")))


class TestSubmodules(unittest.TestCase):
    def git(self, folder, *args):
        subprocess.run(["git", "-c", "protocol.file.allow=always", "-c", "user.name=a",
                        "-c", "user.email=a@example.org", "-c", "commit.gpgsign=false", *args],
                       cwd=folder, check=True, capture_output=True)

    def test_a_submodule_at_another_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            piece, host = Path(tmp) / "piece", Path(tmp) / "host"
            for folder in (piece, host):
                folder.mkdir()
                self.git(folder, "init", "-q")
            self.git(piece, "commit", "-q", "--allow-empty", "-m", "one")
            self.git(host, "submodule", "add", "-q", str(piece), "tools")
            self.git(host, "commit", "-q", "-m", "pin")
            self.assertEqual(report.drifted(host), [])
            self.git(host / "tools", "commit", "-q", "--allow-empty", "-m", "two")
            self.assertEqual(report.drifted(host), ["tools"])
            shown = said(lambda: report.Report("fr").drift(host))
            self.assertIn("Sous-modules décalés de la version épinglée : tools", shown)
            self.assertIn("git submodule update --init", shown)

    def test_outside_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(report.drifted(Path(tmp)), [])


class TestAssemble(unittest.TestCase):
    """build.assemble keeps what the assembler writes with --messages."""

    def assemble(self, status, verbose=False):
        def assembler(cmd, **kwargs):
            Path(cmd[cmd.index("--messages") + 1]).write_text(json.dumps(
                {"summary": "assembled dev", "warnings": [UNTRANSLATED]}))
            return subprocess.CompletedProcess(cmd, status)
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(build, "INTERNAL", Path(tmp)), \
                mock.patch.object(build, "_themed", True), \
                mock.patch.object(build, "lean_status"), \
                mock.patch.object(build, "REPORT", report.Report("fr", verbose)), \
                mock.patch.object(build.subprocess, "run", assembler):
            try:
                shown = said(lambda: build.assemble("dev"))
            finally:
                self.kept = build.REPORT.warnings
        return shown

    def test_nothing_is_printed_and_the_warnings_are_kept(self):
        self.assertEqual(self.assemble(0), "")
        self.assertEqual(self.kept, [UNTRANSLATED])
        self.assertIn("assembled dev", self.assemble(0, verbose=True))

    def test_the_warnings_are_kept_when_it_stops(self):
        with self.assertRaises(build.BuildError):
            self.assemble(1)
        self.assertEqual(self.kept, [UNTRANSLATED])


class TestSitePages(unittest.TestCase):
    """What build.build_site says of its pages, Quarto and the assembler replaced."""

    def build(self, changed, pages=("index.qmd", "chap-a.qmd", "td-1.qmd")):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "numbering.json").write_text('{"bricks": {}}')
            site = build.Site(review=False)
            with contextlib.ExitStack() as stack:
                for name, value in (("ROOT", root), ("RENDER", root), ("INTERNAL", root),
                                    ("REPORT", report.Report("fr")), ("assemble", lambda *a: root),
                                    ("build_languages", lambda: [None]),
                                    ("language_code", lambda language: "fr"),
                                    ("figures", lambda: None), ("instantiate", lambda *a: None),
                                    ("documents", lambda *a: []), ("site_pages", lambda docs: pages),
                                    ("page_inputs", lambda page, *a: [root / page]),
                                    ("page_doc", lambda *a: None), ("quarto_env", lambda doc: {}),
                                    ("run", lambda *a, **kw: None)):
                    stack.enter_context(mock.patch.object(build, name, value))
                stack.enter_context(mock.patch.object(build.search_index, "update"))
                site.output.mkdir()
                for page in pages:
                    (root / page).write_text("x")
                    (site.output / page.replace(".qmd", ".html")).write_text("x")
                said(lambda: build.build_site(site))
                for page in changed:
                    (root / page).write_text("y")
                rendered = []
                shown = said(lambda: rendered.append(build.build_site(site)))
        self.assertEqual(rendered, [len(changed)])
        return shown

    def test_the_pages(self):
        self.assertIn("3 pages, toutes à jour", self.build([]))
        self.assertIn("1 page, à jour", self.build([], ["slides.qmd"]))
        one = self.build(["chap-a.qmd"])
        self.assertIn("1 page refaite : chap-a", one)
        self.assertNotIn("à refaire", one)
        two = self.build(["chap-a.qmd", "td-1.qmd"])
        self.assertIn("2 pages à refaire sur 3", two)
        self.assertIn("2 pages refaites", two)


class TestRunDetail(unittest.TestCase):
    CODE = "import sys; [print('line', i) for i in range(40)]; sys.exit({})"

    def test_quiet_when_it_works_whole_when_it_fails(self):
        self.assertEqual(said(lambda: build.run_detail([sys.executable, "-c",
                                                        self.CODE.format(0)])), "")
        def fails():
            with self.assertRaises(build.BuildError):
                build.run_detail([sys.executable, "-c", self.CODE.format(1)])
        shown = said(fails)
        self.assertIn("line 0\n", shown)
        self.assertIn("line 39\n", shown)
        self.assertNotIn("failed.log", shown)


class TestShowFailure(unittest.TestCase):
    def show(self, output: str, **options) -> tuple[str, Path]:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        log = Path(folder.name) / "internal/failed.log"
        with mock.patch.object(build, "ROOT", Path(folder.name)), \
                mock.patch.object(build, "FAILURE_LOG", log):
            return said(lambda: build.show_failure(output, **options)), log

    def test_a_long_output_is_cut_and_kept_in_a_file(self):
        shown, log = self.show("\n".join(f"line {i}." for i in range(40)), tail=5)
        self.assertNotIn("line 34.", shown)
        self.assertIn("line 35.", shown)
        self.assertIn("the last 5 lines of 40; all of them: internal/failed.log", shown)
        self.assertEqual(len(log.read_text().splitlines()), 40)

    def test_a_short_output_is_whole_without_a_file(self):
        shown, log = self.show("one\ntwo\n")
        self.assertIn("one\ntwo\n", shown)
        self.assertFalse(log.exists())

    def test_no_colour_code_outside_a_terminal(self):
        shown, _ = self.show("\x1b[91mERROR: x\x1b[39m")
        self.assertIn("ERROR: x\n", shown)
        self.assertNotIn("\x1b", shown)


if __name__ == "__main__":
    unittest.main()
