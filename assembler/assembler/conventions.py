"""The writing rules of ocourses/conventions checked on the tree of bricks.

The pilot of ocourses/.github#2 (step 4): the rules that ocots-lint checked on LaTeX,
checked here on the bricks, without regular expressions on the text.

  P2  boxes in a row without text between them (a proof or a solution follows its box: it
      does not count); three exceptions: a series of exercises, the entry into a remark
      (what comes out of it is still under the rule), and a series of examples that a text
      introduces
  P5  more than three remarks in a row: the content has left the thread

An exemption comes before the blocks it is about, with its reason:
    <!-- ocots-lint: ignore P5 — four independent and optional remarks -->

These are warnings: the review build shows them on the page they are about.
"""

from __future__ import annotations

from .tree import Brick, Tree, Warning_

BOXES = {"definition", "theorem", "proposition", "corollary", "lemma", "assumption", "remark",
         "example", "exercise"}
ATTACHED = {"proof", "solution"}


def check(tree: Tree) -> list[str]:
    bricks: dict[str, Brick] = {b.label: b for b in tree.bricks}
    page = {f["file"]: f.get("page") for f in tree.files}
    warnings: list[str] = []
    for file, flow in tree.flow.items():
        ignored: set[str] = set()
        previous: Brick | None = None   # the last box, with no text since
        remarks: list[str] = []
        after_text = False              # text (not a header) since the last box
        introduced = False              # the current series of examples follows a text
        for kind, value in flow:
            if kind == "ignore":
                ignored.add(value.split()[0])
                continue
            if kind != "brick":  # text or header: the thread goes on
                previous = None
                after_text = kind == "text"
                _remarks(remarks, ignored, file, page, warnings)
                remarks, ignored = [], set()
                continue
            b = bricks.get(value)
            if b is None or b.kind in ATTACHED:
                continue
            if b.kind not in BOXES:  # a figure, a paragraph of prose: part of the thread
                previous = None
                after_text = True
                continue
            same = previous is not None and previous.kind == b.kind
            if b.kind == "example" and not same:
                introduced = after_text
            after_text = False
            exception = (b.kind == "remark" or (same and b.kind == "exercise")
                         or (same and b.kind == "example" and introduced))
            if previous is not None and not exception and "P2" not in ignored:
                warnings.append(Warning_(f"P2 — {previous.label} then {b.label}: two boxes "
                                         "without text between them (conventions, P2)",
                                         page.get(file), file=f"content/{file}",
                                         label=b.label))
            previous = b
            if b.kind == "remark":
                remarks.append(b.label)
            else:
                _remarks(remarks, ignored, file, page, warnings)
                remarks = []
        _remarks(remarks, ignored, file, page, warnings)
    return warnings


def exemptions(tree: Tree, rule: str) -> list[dict]:
    """The exemptions of a rule that the author wrote, with their reasons (checks.py)."""
    return [{"file": f"content/{file}", "reason": value.partition(" ")[2].strip(" —–-")}
            for file, flow in tree.flow.items() for kind, value in flow
            if kind == "ignore" and value.split()[0] == rule]


def _remarks(remarks, ignored, file, page, warnings):
    if len(remarks) > 3 and "P5" not in ignored:
        warnings.append(Warning_(f"P5 — {len(remarks)} remarks in a row ({remarks[0]} to "
                                 f"{remarks[-1]}): the content has left the thread "
                                 "(conventions, P5)",
                                 page.get(file), file=f"content/{file}", label=remarks[0]))
