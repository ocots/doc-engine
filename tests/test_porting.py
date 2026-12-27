"""The guide docs/porting.md stays right: its example is converted by Pandoc as the table says, and
its rewritten form is assembled. Its links lead to a title.

Run by ./build test and bin/test (they call `quarto pandoc`).
"""

import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assembler"))

from tests.test_filtre import assemble_run, quarto, render  # noqa: E402
from tests.test_writing import examples  # noqa: E402

DOCS = Path(__file__).resolve().parents[1] / "docs"
GUIDE = (DOCS / "porting.md").read_text()
FILES = {
    "metadata.toml": 'title = "Mean"\nshort-title = "Mean"\nlanguage = "en"\n'
                     'division = "chapter"\npdf = "poly"\nyear = "2026"\n\n'
                     '[[author]]\nname = "Author"\n',
    "structure.toml": '[[section]]\nid = "chap:mean"\nfile = "mean/mean.qmd"\n'
                      'status = "published"\n',
    "macros.tex": "\\providecommand{\\mean}[1]{\\overline{#1}}\n",
    "references.bib": "",
    "journal.md": "# Changelog\n\n## Unreleased\n\n- First version.\n",
}


def write(content: Path) -> None:
    shutil.rmtree(content)
    for name, text in (FILES | examples(GUIDE)).items():
        path = content / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


class TestPorting(unittest.TestCase):
    def test_what_pandoc_makes_of_the_example(self):
        before = re.search(r"<!-- before -->\n```latex\n(.*?)^```$", GUIDE, re.S | re.M)[1]
        command = re.search(r"^quarto pandoc (.*) theorems\.tex chapter\.tex", GUIDE, re.M)
        options = command[1].split()
        def draft(text: str) -> str:
            return subprocess.run([*quarto.pandoc(), *options], input=text, capture_output=True,
                                  text=True, check=True).stdout

        theorems = "\\newtheorem{definition}{Definition}\n\\newtheorem{proposition}{Proposition}\n"
        converted = draft(theorems + before)
        for kept in ("{#def:mean .definition}", "(Mean)", "\\mean{x}", "reference-type="):
            self.assertIn(kept, converted)
        self.assertNotIn("\\index", converted)
        self.assertNotIn("(Mean)", draft(before))

    def test_the_example_rewritten(self):
        run, root = assemble_run("dev", write)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn("WARNING", run.stdout + run.stderr)
        page = " ".join(render(root, "chap-mean.qmd", "html").split())
        self.assertIn("Proposition", page)
        self.assertNotIn(":::", page)

    def test_the_links_lead_to_a_title(self):
        for name, anchor in re.findall(r"\]\(([\w./-]*)#([\w-]+)\)", GUIDE):
            if name == "../README.md":  # bin/test does not copy it into its host
                continue
            text = (DOCS / name).read_text() if name else GUIDE
            titles = [re.sub(r"[^\w -]", "", t.lower()).strip().replace(" ", "-")
                      for t in re.findall(r"^#+ (.*)$", text, re.M)]
            self.assertIn(anchor, titles, name)


if __name__ == "__main__":
    unittest.main()
