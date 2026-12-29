"""Contract with the style (ocots/design-tokens): what its window Reading reads in a chapter.

Reading hides blocks of the page by their classes (quarto/_reading.scss, assets/chrome.html). It
takes for running text every block of the page whose class it does not know: a class renamed or
added here would make the block disappear with the text, without any error. So this test renders a
chapter that holds every kind of block, and fails when a block changes its class, or when the
filter writes a class that nobody has sorted.

When it fails on purpose: change design-tokens first (its lists $ocots-known and $ocots-parts),
then the lists below.
"""

import re
import shutil
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.test_contrat import contract_course  # noqa: E402
from tests.test_filtre import FILTER, assemble, render  # noqa: E402

# the blocks that Reading knows, directly in the page or in a section of it
BLOCKS = {"ocots-box", "ocots-proof-wrap", "ocots-figure", "ocots-quiz", "activite-bloc",
          "ocots-with-explorer"}
# the parts of the page, never hidden; chrome.html moves the languages to the bar
PARTS = {"ocots-macros", "ocots-kicker", "ocots-lang", "ocots-page-title"}
# the classes that the filter writes, but not directly in the page of a chapter
ELSEWHERE = {
    # the slides
    "ocots-activities", "ocots-bonus", "ocots-invite-prompt", "ocots-opening", "ocots-proof-poly",
    "ocots-site-link", "ocots-skills", "ocots-skills-slide", "ocots-slide-activities",
    "ocots-figure-sized", "ocots-slide-brick", "ocots-slide-crumb", "ocots-slide-section", "ocots-special-case",
    # the review build (Reading keeps every class in ocots-rv)
    "ocots-rv", "ocots-rv-bar", "ocots-rv-col", "ocots-rv-grid", "ocots-rv-omitted",
    "ocots-rv-page", "ocots-rv-variant", "ocots-rv-view",
    # the page of a part, a practical work, an exam, a tutorial
    "ocots-part", "ocots-title-row", "ocots-title-text", "ocots-instructions", "ocots-origin",
    # inside a block or a paragraph of a chapter, but not of the one below
    "ocots-lean-note", "ocots-making-of-none", "ocots-ref-omitted",
}

BOXES = {"definition", "theorem", "proposition", "corollary", "lemma", "assumption", "remark",
         "example", "exercise"}
VOID = {"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}

# what the course of the contract of numbering.json does not have
MORE = """
::: {#prop:courte}
Un énoncé sans bloc Explorer.
:::

::: {proof-of="prop:courte"}
Une preuve seule.
:::

::: {#cor:un}
Un corollaire.
:::

::: {#lem:un}
Un lemme.
:::

::: {#hyp:une}
Une hypothèse.
:::

::: {#rem:une}
Une remarque.
:::

::: {#exa:un}
Un exemple.
:::

::: {#p:prose}
De la prose, avec une équation :
$$
\\label{eq:une}
x = x.
$$
:::

::: {.quiz about="def:objet"}
Une question ?

- [x] Oui
- [ ] Non

    Une explication.

:::: answer
Oui.
::::
:::
"""


class Node:
    def __init__(self, tag: str, attrs: dict[str, str], parent: "Node | None"):
        self.tag, self.attrs, self.parent = tag, attrs, parent
        self.children: list[Node] = []

    @property
    def classes(self) -> set[str]:
        return set(self.attrs.get("class", "").split())

    def inside(self) -> set[str]:
        """The classes of the nodes below."""
        return set().union(*(c.classes | c.inside() for c in self.children))

    def all(self, name: str) -> list["Node"]:
        """The nodes below that have this class, in the order of the page."""
        return [n for c in self.children
                for n in ([c] if name in c.classes else []) + c.all(name)]


class Page(HTMLParser):
    def __init__(self, text: str):
        super().__init__()
        self.root = self.here = Node("", {}, None)
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: v or "" for k, v in attrs}, self.here)
        self.here.children.append(node)
        if tag not in VOID:
            self.here = node

    def handle_endtag(self, tag):
        assert self.here.tag == tag, f"</{tag}> closes <{self.here.tag}>"
        self.here = self.here.parent


def every_kind(content: Path) -> None:
    contract_course(content)
    chapter = content / "1-chap/chap.qmd"
    chapter.write_text(chapter.read_text() + MORE)


class TestReading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = assemble("public", every_kind)
        cls.addClassCleanup(shutil.rmtree, root, ignore_errors=True)
        cls.html = render(root, "chap-un.qmd", "html", "ocots-macros=../content/macros.tex")
        cls.page = Page(cls.html).root

    def one(self, label: str) -> Node:
        found = [n for n in self.page.children if n.attrs.get("id") == label]
        self.assertEqual(len(found), 1, f"{label} is not directly in the page")
        return found[0]

    def test_a_chapter_is_known_by_its_title(self):
        # Reading is offered, and hides, only where an h1 of the page has an id in chap:
        self.assertEqual([n.attrs["id"] for n in self.page.children if n.tag == "h1"], ["chap:un"])

    def test_every_block_of_the_page_is_known_or_is_text(self):
        seen = set()
        for node in self.page.children:
            if node.tag in {"script", "h2", "h3"}:
                continue
            with self.subTest(tag=node.tag, attrs=node.attrs):
                known = node.classes & (BLOCKS | PARTS)
                seen |= known
                if not known:  # text: neither a class nor an id says that it is something else
                    self.assertEqual(node.attrs, {}, "Reading would hide this block with the text")
                    self.assertIn(node.tag, {"p", "ul", "ol"})
        self.assertEqual(seen, BLOCKS | PARTS, "the page no longer shows every kind of block")

    def test_every_class_of_the_filter_is_sorted(self):
        # a new kind of block is not in the page above: its class at least has to be sorted (the
        # test above sorts those of the page, and what they hold needs nothing)
        source = "".join(f.read_text() for f in [FILTER, *sorted(FILTER.with_suffix("").glob("*.lua"))])
        written = {name for value in re.findall(r"""class ?= ?"([^"\n]*)""", source)
                   for name in re.findall(r"(?:ocots|activite)-[\w-]*\w(?![\w-])", value)}
        inside = {name for top in self.page.children for name in top.inside()}
        lists = BLOCKS | PARTS | ELSEWHERE | inside
        self.assertGreater(len(written), 30, "the filter no longer writes its classes this way")
        self.assertEqual(written - lists, set(), "directly in the page of a chapter? Then "
                         "design-tokens must know it (BLOCKS, PARTS); otherwise ELSEWHERE")
        self.assertEqual(ELSEWHERE - written, set(), "no longer written: remove from ELSEWHERE")
        self.assertEqual(ELSEWHERE & inside, set(), "in the page: remove from ELSEWHERE")

    def test_a_box_has_the_class_of_its_kind(self):
        labels = {"definition": "def:objet", "theorem": "thm:principal", "proposition": "prop:courte",
                  "corollary": "cor:un", "lemma": "lem:un", "assumption": "hyp:une", "remark": "rem:une",
                  "example": "exa:un", "exercise": "exo:premier"}
        self.assertEqual(set(labels), BOXES)
        for kind, label in labels.items():
            with self.subTest(kind=kind):
                box = self.one(label)
                self.assertEqual(box.classes, {"ocots-box", f"ocots-{kind}"})
                self.assertEqual(len(box.all("ocots-box-body")), 1)

    def test_a_proof_is_not_a_solution(self):
        for wrap in self.page.all("ocots-proof-wrap"):
            solution = wrap.attrs.get("data-solution-of")
            with self.subTest(solution=solution):
                fold = wrap.children[0]
                self.assertEqual((fold.tag, len(wrap.children)), ("details", 1))
                self.assertIn("ocots-proof", fold.classes)
                self.assertEqual("ocots-solution" in fold.classes, solution is not None)

    def test_a_solution_names_its_exercise(self):
        # its value is the id of the box: chrome.html shows one with the other
        solutions = [n.attrs["data-solution-of"] for n in self.page.children
                     if "data-solution-of" in n.attrs]
        self.assertEqual(solutions, ["exo:premier"])
        self.assertIn("ocots-exercise", self.one(solutions[0]).classes)

    def test_the_proof_and_the_explorer_side_by_side(self):
        # chrome.html finds the place of the block Explorer by its div without a class
        (both,) = self.page.all("ocots-with-explorer")
        proof, place = both.children
        self.assertEqual(proof.classes, {"ocots-proof-wrap"})
        self.assertEqual((place.tag, place.attrs), ("div", {}))
        self.assertEqual([(n.tag, n.classes) for n in place.children],
                         [("details", {"ocots-fold", "ocots-explorer"})])

    def test_the_badge_and_the_making_of(self):
        self.assertEqual(len(self.one("thm:principal").all("ocots-lean-badge")), 1)
        making_of = [n.tag for n in self.one("fig:essai").children if "ocots-making-of" in n.classes]
        self.assertEqual(making_of, ["details"])


if __name__ == "__main__":
    unittest.main()
