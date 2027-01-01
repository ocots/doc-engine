"""What ./build says: its parts, the warnings given once, the submodules, the end."""

import ast
import contextlib
import io
import json
import os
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
import environments  # noqa: E402
import host  # noqa: E402
import lean_library  # noqa: E402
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
    for name in ("build.py", "environments.py", "host.py", "lean_library.py", "lock.py",
                 "phone.py", "report.py", "server.py", "verify.py", "data_check.py"):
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


class TestHook(unittest.TestCase):
    """The warning about a pre-commit hook that this clone does not run."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = {k: v for k, v in os.environ.items() if k != "CI" and not k.startswith("GIT_")}
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write_hook(self, mode=0o755):
        (self.root / ".githooks").mkdir(exist_ok=True)
        hook = self.root / ".githooks/pre-commit"
        hook.write_text("#!/bin/sh\n")
        hook.chmod(mode)

    def test_said_until_it_is_on(self):
        self.git("init", "-q")
        self.write_hook()
        shown = said(lambda: report.Report("fr").hook(self.root))
        self.assertIn("ne tourne pas à chaque commit", shown)
        self.assertIn("git config core.hooksPath .githooks", shown)
        self.git("config", "core.hooksPath", ".githooks")
        self.assertEqual(said(lambda: report.Report("fr").hook(self.root)), "")

    def test_git_ignores_a_hook_that_cannot_be_run(self):
        self.git("init", "-q")
        self.git("config", "core.hooksPath", ".githooks")
        self.write_hook(0o644)
        self.assertTrue(report.hook_is_off(self.root))

    def test_nothing_to_say(self):
        self.write_hook()
        self.assertFalse(report.hook_is_off(self.root), "outside git")
        self.git("init", "-q")
        with mock.patch.dict(os.environ, {"CI": "true"}):
            self.assertFalse(report.hook_is_off(self.root), "in CI")
        (self.root / ".githooks/pre-commit").unlink()
        self.assertFalse(report.hook_is_off(self.root), "no hook")


class TestAssemble(unittest.TestCase):
    """build.assemble keeps what the assembler writes with --messages."""

    def assemble(self, status, verbose=False):
        def assembler(cmd, **kwargs):
            Path(cmd[cmd.index("--messages") + 1]).write_text(json.dumps(
                {"summary": "assembled dev", "warnings": [UNTRANSLATED]}))
            return subprocess.CompletedProcess(cmd, status)
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(host, "INTERNAL", Path(tmp)), \
                mock.patch.object(build, "_themed", True), \
                mock.patch.object(lean_library, "lean_status"), \
                mock.patch.object(host, "REPORT", report.Report("fr", verbose)), \
                mock.patch.object(build.subprocess, "run", assembler):
            try:
                shown = said(lambda: build.assemble("dev"))
            finally:
                self.kept = host.REPORT.warnings
        return shown

    def test_nothing_is_printed_and_the_warnings_are_kept(self):
        self.assertEqual(self.assemble(0), "")
        self.assertEqual(self.kept, [UNTRANSLATED])
        self.assertIn("assembled dev", self.assemble(0, verbose=True))

    def test_the_warnings_are_kept_when_it_stops(self):
        with self.assertRaises(host.BuildError):
            self.assemble(1)
        self.assertEqual(self.kept, [UNTRANSLATED])


class TestSitePages(unittest.TestCase):
    """What build.build_site says of its pages, Quarto and the assembler replaced."""

    def build(self, changed, pages=("index.qmd", "chap-a.qmd", "td-1.qmd"), before=None,
              full=False):
        """What the second build says, some pages CHANGED since the first; BEFORE changes
        something else, given the site and the folder."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "numbering.json").write_text('{"bricks": {}}')
            site = build.Site(review=False)
            with contextlib.ExitStack() as stack:
                for module, name, value in (
                        (host, "ROOT", root),
                        (host, "RENDER", root),
                        (host, "INTERNAL", root),
                        (host, "REPORT", report.Report("fr")),
                        (build, "assemble", lambda *a: root),
                        (host, "build_languages", lambda: [None]),
                        (host, "language_code", lambda language: "fr"),
                        (build, "figures", lambda: None),
                        (environments, "instantiate", lambda *a: None),
                        (host, "documents", lambda *a: []),
                        (build, "site_pages", lambda docs: pages),
                        (build, "page_inputs", lambda page, *a: [root / page]),
                        (environments, "page_doc", lambda *a: None),
                        (environments, "quarto_env", lambda doc: {}),
                        (host, "run", lambda cmd, **kw: (site.output / cmd[2].replace(
                            ".qmd", ".html")).write_text("x"))):
                    stack.enter_context(mock.patch.object(module, name, value))
                stack.enter_context(mock.patch.object(build.search_index, "update"))
                site.output.mkdir()
                for page in pages:
                    (root / page).write_text("x")
                    (site.output / page.replace(".qmd", ".html")).write_text("x")
                said(lambda: build.build_site(site))
                for page in changed:
                    (root / page).write_text("y")
                if before:
                    before(site, root)
                rendered = []
                shown = said(lambda: rendered.append(build.build_site(site, full)))
                self.assertIn("à jour", said(lambda: build.build_site(site)))
        if not before and not full:
            self.assertEqual(rendered, [len(changed)])
        return shown

    def test_the_pages(self):
        self.assertIn("3 pages, toutes à jour", self.build([]))
        self.assertIn("1 page, à jour", self.build([], ["slides.qmd"]))
        one = self.build(["chap-a.qmd"])
        self.assertIn("1 page refaite : chap-a", one)
        self.assertIn("chap-a à refaire : ", one)
        two = self.build(["chap-a.qmd", "td-1.qmd"])
        self.assertIn("2 pages à refaire sur 3 : ", two)
        self.assertIn("2 pages refaites", two)


    def test_a_missing_page(self):
        self.assertIn("td-1 à refaire : page absente", self.build(
            [], before=lambda site, root: (site.output / "td-1.html").unlink()))

    def test_full(self):
        self.assertIn("3 pages à refaire sur 3 : demandé par --full", self.build([], full=True))

    def test_never_built(self):
        self.assertIn("3 pages à refaire sur 3 : jamais construit", self.build(
            [], before=lambda site, root: site.state.unlink()))

    def test_the_state_of_an_older_engine(self):
        self.assertIn("3 pages à refaire sur 3 : moteur modifié", self.build(
            [], before=lambda site, root: site.state.write_text(json.dumps(
                {page: "0" * 64 for page in ("index.qmd", "chap-a.qmd", "td-1.qmd")}))))


class TestWhy(unittest.TestCase):
    """The reason why a page is rendered again, from the files that changed."""

    FILES = {"render/chap-a.qmd": "1", "render/_quarto-generated.yml": "1",
             "out/internal/assembly/public/fr/numbering.json": "1", "content/a.qmd": "1",
             "render/ocots-style/tokens.toml": "1", "tools/render/filters/ocots.lua": "1",
             "render/_quarto.yml": "1"}

    def why(self, *changed):
        return build.why("chap-a.qmd", self.FILES, self.FILES | dict.fromkeys(changed, "2"))

    def test_each_kind(self):
        for file, kind in (("content/a.qmd", "source"), ("render/ocots-style/tokens.toml", "style"),
                           ("render/_quarto.yml", "settings"),
                           ("tools/render/filters/ocots.lua", "engine"),
                           ("render/chap-a.qmd", "numbering, menu or references")):
            self.assertEqual(self.why(file), (kind, {file}))

    def test_the_cause_and_not_its_effects(self):
        self.assertEqual(self.why("content/a.qmd", "render/chap-a.qmd",
                                  "out/internal/assembly/public/fr/numbering.json"),
                         ("source", {"content/a.qmd"}))

    def test_a_new_file_and_a_removed_one(self):
        new = {k: v for k, v in self.FILES.items() if k != "content/a.qmd"} | {"content/b.qmd": "1"}
        self.assertEqual(build.why("chap-a.qmd", self.FILES, new),
                         ("source", {"content/a.qmd", "content/b.qmd"}))

    def test_the_only_file_is_named(self):
        prints = {p: self.FILES | {"render/ocots-style/tokens.toml": "2"} for p in ("a", "b")}
        state = {"a": self.FILES, "b": self.FILES}
        with mock.patch.object(host, "REPORT", report.Report("fr")):
            self.assertEqual(build.reasons(["a", "b"], state, prints, False),
                             "style modifié (render/ocots-style/tokens.toml)")
            self.assertEqual(build.reasons(["a"], state, {"a": self.FILES | {
                "render/_quarto-generated.yml": "2"}}, False),
                             "numérotation, menu ou renvois modifiés")  # a generated file


class TestInputs(unittest.TestCase):
    def test_a_pdf_does_not_render_the_pages_again(self):
        # regression: ./build pdf left its .aux in the assembly, and every page was rendered
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "page.qmd").write_text("x")
            (root / "assembly").mkdir()
            (root / "assembly/numbering.json").write_text("{}")
            with mock.patch.object(host, "ROOT", root), mock.patch.object(host, "RENDER", root), \
                    mock.patch.object(build, "GLOBAL_INPUTS", []):
                before = build.page_inputs("page.qmd", {}, root / "assembly")
                (root / "assembly/poly.aux").write_text("x")
                self.assertEqual(build.page_inputs("page.qmd", {}, root / "assembly"), before)
        self.assertIn("numbering.json", [p.name for p in before])


class TestAll(unittest.TestCase):
    def test_one_assembly_for_the_pdfs_and_the_notebooks(self):
        done = []
        with contextlib.ExitStack() as stack:
            for module, name, value in (
                    (build, "assemble", lambda edition, language: done.append((edition, language))),
                    (host, "build_languages", lambda only=None: ["en", None]),
                    (host, "documents", lambda *a: []),
                    (environments, "quarto_julia", lambda: None),
                    (build, "build_sites", lambda *a: 0),
                    (build, "results", lambda *a: [])):
                stack.enter_context(mock.patch.object(module, name, value))
            for name in ("pdf_dir", "tp_dir"):
                stack.enter_context(mock.patch.object(host, name))
            said(lambda: build.main(["all"]))
        self.assertEqual(done, [("public", "en"), ("public", None)])


class TestRunDetail(unittest.TestCase):
    CODE = "import sys; [print('line', i) for i in range(40)]; sys.exit({})"

    def test_quiet_when_it_works_whole_when_it_fails(self):
        self.assertEqual(said(lambda: host.run_detail([sys.executable, "-c",
                                                        self.CODE.format(0)])), "")
        def fails():
            with self.assertRaises(host.BuildError):
                host.run_detail([sys.executable, "-c", self.CODE.format(1)])
        shown = said(fails)
        self.assertIn("line 0\n", shown)
        self.assertIn("line 39\n", shown)
        self.assertNotIn("failed.log", shown)


class TestShowFailure(unittest.TestCase):
    def show(self, output: str, **options) -> tuple[str, Path]:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        log = Path(folder.name) / "internal/failed.log"
        with mock.patch.object(host, "ROOT", Path(folder.name)), \
                mock.patch.object(host, "FAILURE_LOG", log):
            return said(lambda: host.show_failure(output, **options)), log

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
