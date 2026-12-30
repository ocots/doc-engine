"""The cards of the home page of the site (ocourses/demo-course.dev#149).

A card per chapter, tutorial and practical work, in the order in which one works: a tutorial
comes right after the last chapter it draws on. The cards of a part are under its title. Each
says what its page is for, in the words of the page itself, so that nothing is written twice:

- a tutorial has its objectives (::: {.objectives});
- any other page, its opening paragraph, before its first section.

Only the first sentence is kept, and a long one is cut at a word (with a warning for a chapter). When the paragraph announces a
list ("you can:"), the items of the list are part of the sentence. The picture of a chapter is
its first figure, as the site draws it. structure.toml may give another to any of them (picture):
an image, or a figure by its label, animated on the card when it has an interactive version.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from . import quarto
from .figures import figure_files
from .tree import (
    COURSE,
    DOCUMENTS,
    Tree,
    Warning_,
    _pandoc_json,
    attr,
    brick_kind,
    read_ast,
    stringify,
)

LIMIT = 240            # characters of an objective
ENDS = (".", "!", "?", "…")
CLOSING = "»”\"')"
SPACES = ("Space", "SoftBreak", "LineBreak")


# ---------------------------------------------------------------- the objective of a page

def _with_list(blocks: list, i: int) -> list:
    """The inlines of paragraph i, followed by the items of the list it announces, if any: "you
    can:" says nothing alone. A comma joins two items when the first has no mark of its own."""
    inlines = blocks[i]["c"]
    following = blocks[i + 1] if i + 1 < len(blocks) else {"t": ""}
    if following["t"] not in ("BulletList", "OrderedList") \
            or not stringify(inlines).rstrip().endswith(":"):
        return inlines
    items = following["c"] if following["t"] == "BulletList" else following["c"][1]
    texts = [item[0]["c"] for item in items if item and item[0]["t"] in ("Para", "Plain")]
    out = list(inlines)
    for k, text in enumerate(texts):
        out += [{"t": "Space"}, *text]
        if k < len(texts) - 1 and not stringify(text).rstrip().endswith((",", ";", *ENDS)):
            out.append({"t": "Str", "c": ","})
    return out


def _opening(blocks: list) -> list:
    """The inlines of the paragraph that says what a page is for, [] when it has none."""
    for b in blocks:
        if b["t"] == "Div" and "objectives" in attr(b)[1]:
            inside = b["c"][1]
            return next((_with_list(inside, i) for i, x in enumerate(inside)
                         if x["t"] in ("Para", "Plain")), [])
    for i, b in enumerate(blocks):
        if b["t"] == "Header" and b["c"][0] > 1 or brick_kind(b)[0]:
            return []
        if b["t"] == "Para":
            return _with_list(blocks, i)
    return []


def _plain(inlines: list) -> list:
    """The inlines for a card: without notes, marks of the index or links (the card is one); the
    alternatives of a practical work in several languages side by side."""
    out = []
    for i in inlines:
        t = i["t"]
        if t in ("Note", "RawInline", "Image"):
            continue
        if t == "Span" and "code" in i["c"][0][1]:
            for k, code in enumerate(x for x in i["c"][1] if x["t"] not in SPACES):
                if k:
                    out += [{"t": "Space"}, {"t": "Str", "c": "/"}, {"t": "Space"}]
                out.append({"t": "Code", "c": [["", [], []], code["c"][1]]}
                           if code["t"] == "Code" else code)
        elif t in ("Span", "Link"):
            out += _plain(i["c"][1])
        elif t in ("Emph", "Strong"):
            out.append({"t": t, "c": _plain(i["c"])})
        else:
            out.append(i)
    return out


def _ends_sentence(inlines: list, i: int) -> bool:
    """Whether a sentence ends at inline i: a final mark, then a capital or nothing. "chap. 2"
    and "cf. the text" go on."""
    if inlines[i]["t"] not in ("Str", "Quoted", "Emph", "Strong") \
            or not stringify([inlines[i]]).rstrip(CLOSING).endswith(ENDS):
        return False
    rest = stringify(inlines[i + 1:]).lstrip()
    return not rest or (inlines[i + 1]["t"] in SPACES and (rest[0].isupper() or rest[0] in "«“$"))


def first_sentence(inlines: list, limit: int = LIMIT) -> list:
    """The first sentence, cut at a word with an ellipsis when it is longer than `limit`."""
    inlines = _plain(inlines)
    for i in range(len(inlines)):
        if _ends_sentence(inlines, i):
            inlines = inlines[:i + 1]
            break
    if len(stringify(inlines)) <= limit:
        return inlines
    cut = next((i for i in range(len(inlines) - 1, 0, -1) if inlines[i]["t"] in SPACES
                and len(stringify(inlines[:i])) < limit), 0)
    kept = inlines[:cut]
    if kept and kept[-1]["t"] == "Str":  # no comma before the ellipsis
        kept = [*kept[:-1], {"t": "Str", "c": kept[-1]["c"].rstrip(",;:")}]
    return [*kept, {"t": "Str", "c": "…"}]


def _markdown(paragraphs: list[list]) -> list[str]:
    """Paragraphs of inlines as Markdown, a line each, in a single run of pandoc."""
    if not paragraphs:
        return []
    document = {**json.loads(_pandoc_json("")),
                "blocks": [{"t": "Para", "c": p} for p in paragraphs]}
    r = subprocess.run([*quarto.pandoc(), "-f", "json", "-t", "markdown", "--wrap=none"],
                       input=json.dumps(document), check=True, capture_output=True, text=True)
    return r.stdout.strip("\n").split("\n\n")


def cut(root: Path, tree: Tree) -> list[str]:
    """A warning for each chapter or part whose first sentence is too long for the home page,
    which cuts it. The list of the objectives of a tutorial may be long."""
    out = []
    for f in tree.files:
        if f["kind"] not in ("section", "part"):
            continue
        opening = _opening(read_ast(root / "content" / f["file"]))
        length = len(stringify(first_sentence(opening, limit=sys.maxsize)))
        if length > LIMIT:
            out.append(Warning_(f"{f['file']}: the first sentence has {length} characters, and the "
                                f"home page cuts it after {LIMIT}: make it shorter", f.get("page"),
                                file=f"content/{f['file']}"))
    return out


def objectives(root: Path, files: list[dict]) -> dict[str, str]:
    """The label of each file -> its objective in Markdown; a page that states none is absent."""
    found = {f["label"]: first_sentence(_opening(read_ast(root / "content" / f["file"])))
             for f in files}
    found = {label: inlines for label, inlines in found.items() if inlines}
    return dict(zip(found, _markdown(list(found.values()))))


# ---------------------------------------------------------------- the order and the pictures

def _drawn_on(f: dict, tree: Tree) -> set[str]:
    """The labels a tutorial or a practical work draws on: the exercises it includes, or else
    what it cites."""
    if f.get("exercises"):
        return set(f["exercises"])
    cited = set(tree.loose_refs.get(f["file"], ()))
    for b in tree.bricks:
        if b.file == f["file"]:
            cited |= set().union(*b.refs.values())
    return cited


def in_order(tree: Tree) -> list[dict]:
    """What the home page shows, in the order in which one works: the parts, which are titles,
    and the files that have a card, the chapters, each followed by the tutorials then the
    practical works whose last chapter it is. One that draws on no chapter comes at the end.
    An exam has no card: the menu lists them."""
    shown = [f for f in tree.files if f["kind"] in COURSE]
    place = {f["page"]: rank for rank, f in enumerate(shown)}  # the page of a chapter -> its rank
    after: dict[int, list[dict]] = {}
    for f in tree.files:
        if f["kind"] == "exam":  # in the menu only: a course gains some every year
            continue
        if f["kind"] in DOCUMENTS:
            pages = {tree.entries[x].page for x in _drawn_on(f, tree) if x in tree.entries}
            ranks = [place[p] for p in pages if p in place]
            after.setdefault(max(ranks, default=len(shown) - 1), []).append(f)
    out = []
    for i, f in enumerate(shown):
        out += [f, *after.get(i, [])]
    return out + after.get(-1, [])  # a course without any chapter


def picture(f: dict, tree: Tree) -> str:
    """The picture of a card, a path from render/, or "": the one that structure.toml declares,
    a figure as the site draws it or an image once copied there (outputs.py); otherwise the first
    figure of a chapter."""
    declared = f.get("picture", "")
    if declared.startswith("fig:"):
        return f"generated/{declared.removeprefix('fig:')}.svg"
    if declared:
        return f"generated/card-{f['label'].replace(':', '-')}{Path(declared).suffix}"
    if f["kind"] in DOCUMENTS:
        return ""
    figure = next((b.figure for b in tree.bricks if b.file == f["file"] and b.figure), None)
    return f"generated/{Path(figure['tex']).stem}.svg" if figure else ""


def animations(root: Path, files: list[dict]) -> dict[str, str]:
    """The label of each file whose picture is a figure with an interactive version -> that
    version, a file of the repository."""
    declared = {f["label"]: f["picture"] for f in files
                if f.get("picture", "").startswith("fig:")}
    found = {label: figure_files(root, figure).get("ojs") for label, figure in declared.items()}
    return {label: ojs for label, ojs in found.items() if ojs}
