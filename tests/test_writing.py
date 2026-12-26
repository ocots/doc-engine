"""The guide docs/writing.md stays right: its examples are the files of a small course, which is
assembled and rendered here, and its table of prefixes is the one of the assembler.

Run by ./build test and bin/test (they call `quarto pandoc`).
"""

import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assembler"))
from assemble import METADATA  # noqa: E402
from assembler.tree import PREFIXES  # noqa: E402
from assembler.vocabulary import ATTRIBUTES, CLASSES  # noqa: E402

from tests.test_filtre import assemble_run, render  # noqa: E402

GUIDE = (Path(__file__).resolve().parents[1] / "docs/writing.md").read_text()
# <!-- file: name --> then a fenced block: a piece of this file of content/
EXAMPLE = re.compile(r"^<!-- file: (\S+) -->\n(`{3,})\w+\n(.*?)^\2$", re.MULTILINE | re.DOTALL)


def examples(guide: str) -> dict[str, str]:
    """The files of the guide, the pieces of a same file one after the other."""
    files: dict[str, str] = {}
    for name, _, text in EXAMPLE.findall(guide):
        files[name] = files[name] + "\n" + text if name in files else text
    return files


def write(content: Path) -> None:
    """Replace the content of the small course of the tests by the examples of the guide."""
    shutil.rmtree(content)
    for name, text in examples(GUIDE).items():
        path = content / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    # the page of the activity, written by hand: the guide only names it
    pages = content.parent / "render/activites"
    pages.mkdir(parents=True)
    for name in ("band.html", "band.svg"):
        (pages / name).write_text("")


class TestWords(unittest.TestCase):
    """Every word that the engine knows is in the guide: a new one is documented."""

    def missing(self, words, pattern: str) -> list[str]:
        return [w for w in sorted(words) if not re.search(pattern.format(re.escape(w)), GUIDE)]

    def test_attributes(self):
        # solution-of: the old form of an answer, still read, not to be written any more
        self.assertEqual(self.missing(ATTRIBUTES - {"solution-of"}, r"(?<![\w-]){}="), [])

    def test_classes(self):
        self.assertEqual(self.missing(CLASSES, r"(?:\.|::: ){}(?![\w-])"), [])

    def test_metadata(self):
        self.assertEqual(self.missing(METADATA, r"(?m)(?:^|`)\[*{}(?:\]|\.| =|`)"), [])


class TestExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_, cls.root = assemble_run("dev", write)
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)

    def setUp(self):
        self.assertEqual(self.run_.returncode, 0, self.run_.stderr)

    def test_every_example_names_its_file(self):
        fences = re.findall(r"^(`{3,})\w+\n.*?^\1$", GUIDE, re.MULTILINE | re.DOTALL)
        self.assertEqual(len(fences), len(EXAMPLE.findall(GUIDE)))

    def test_only_the_missing_translations_are_warned_of(self):
        text = self.run_.stdout + self.run_.stderr
        self.assertEqual([x for x in text.splitlines() if x.startswith("WARNING")
                          and "is not translated" not in x], [])

    def test_the_chapter(self):
        page = " ".join(render(self.root, "chap-sequences.qmd", "html").split())
        for text in ("Monotone convergence", "Theorem 1.2.1", "is bounded and does not converge"):
            self.assertIn(text, page)
        self.assertNotIn(":::", page)

    def test_the_slides(self):
        page = render(self.root, "slides.qmd", "revealjs")
        for block in ("opening", "flash", "invite-prompt", "bonus"):
            self.assertIn(f"ocots-{block}", page)
        self.assertNotIn(":::", page)

    def test_a_wrong_example_is_refused(self):
        def spoil(content):
            write(content)
            td = content / "td/td1.qmd"
            td.write_text(td.read_text().replace("exo:inverse", "exo:none"))
        r, root = assemble_run("dev", spoil)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("exo:none is not an exercise of the course", r.stderr)


class TestTable(unittest.TestCase):
    def test_the_prefixes(self):
        self.assertEqual(re.findall(r"^\| `(\w+):` \|", GUIDE, re.MULTILINE), list(PREFIXES))


if __name__ == "__main__":
    unittest.main()
