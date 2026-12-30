"""The entries of the index that are probably mistakes.

The marks are [text]{.idxdef} where a word is defined and [text]{.idx} where it is used
(assembler/resources.py). A warning for:

  - two entries that differ only by case, accents, a plural or a sort key: the reader finds the
    word twice;
  - an entry used and never defined, unless a theorem or the like has it: a result is stated;
  - an entry defined at several places;
  - a chapter without any mark, in a document that has an index.

Every mark counts, those of the drafts and of the solutions included. The supplement is another
PDF, with an index of its own: it may define again a word of the course, and use it without
defining it. Which words deserve an entry is not checked: it is a judgment.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .resources import INDEX_CLASSES, marks_of, parse_entry
from .tree import COURSE, SUPPLEMENT, Tree, Warning_, attr, brick_kind, read_ast, stringify

RESULTS = {"theorem", "proposition", "lemma", "corollary"}
PLURAL = re.compile(r"(?<=\w{3})[sx]\b")


@dataclass(frozen=True)
class Found:
    """A mark of the source: its entry as the reader sees it, and where it is."""

    entry: str
    raw: tuple[tuple[str, str], ...]  # the levels, with their sort keys
    definition: bool
    place: str  # the label of the block, or else of the section
    page: str | None
    supplement: bool
    stated: bool  # in the statement of a result


def _marks(root: Path, f: dict) -> list[Found]:
    out, section = [], f["label"]
    for block in read_ast(root / "content" / f["file"]):
        if block["t"] == "Header" and ":" in attr(block)[0]:  # Pandoc makes up the others
            section = attr(block)[0]
        kind, label = brick_kind(block)
        for span, _, _ in marks_of(block):
            _, classes, kvs = span["c"][0]
            text = stringify(span["c"][1])
            entry = dict(kvs).get("entry")
            levels = parse_entry(entry) if entry else ((text, text),)
            out.append(Found(", ".join(t for _, t in levels), levels,
                             any(INDEX_CLASSES.get(c) for c in classes), label or section,
                             f.get("page"), f["kind"] == SUPPLEMENT, kind in RESULTS))
    return out


def _same(entry: str) -> str:
    """What two entries that are almost the same have in common. Mathematics stays as it is."""
    parts = entry.split("$")
    for i in range(0, len(parts), 2):
        letters = unicodedata.normalize("NFD", parts[i].casefold())
        parts[i] = PLURAL.sub("", "".join(c for c in letters if not unicodedata.combining(c)))
    return "$".join(parts)


def _source(levels: tuple[tuple[str, str], ...]) -> str:
    """The entry as the author writes it: key@text, ! before a subentry."""
    def quoted(text: str) -> str:
        return re.sub(r'([!@|"])', r'"\1', text)
    return "!".join(quoted(text) if key == text else f"{quoted(key)}@{quoted(text)}"
                    for key, text in levels)


def _places(marks: list[Found]) -> list[str]:
    return list(dict.fromkeys(m.place for m in marks))


def check(root: Path, tree: Tree) -> list[str]:
    files = [f for f in tree.files if f["kind"] in (*COURSE, SUPPLEMENT)]
    marks = {f["file"]: _marks(root, f) for f in files}
    groups: dict[str, list[Found]] = defaultdict(list)
    for found in marks.values():
        for m in found:
            groups[_same(m.entry)].append(m)
    warnings: list[str] = []

    def warn(text: str, page: str | None, label: str) -> None:
        warnings.append(Warning_(f"index — {text}", page, label=label))

    for group in groups.values():
        forms = {m.raw: m for m in group}
        if len(forms) > 1:
            names = " and ".join(f"“{m.entry}” ({m.place})" for m in forms.values())
            warn(f"{names} are almost the same entry: write them the same way, with the same "
                 "sort key", list(forms.values())[1].page, list(forms.values())[1].place)
        for supplement in (False, True):
            own = [m for m in group if m.supplement == supplement]
            defined = [m for m in own if m.definition]
            stated = any(m.stated for m in own)
            elsewhere = supplement and any(m.definition or m.stated for m in group)
            if own and not (defined or stated or elsewhere):
                warn(f"“{own[0].entry}” is used ({', '.join(_places(own))}) and never defined: "
                     "mark its definition with .idxdef", own[0].page, own[0].place)
            if len(_places(defined)) > 1:
                places = _places(defined)
                warn(f"“{defined[0].entry}” is defined at {len(places)} places "
                     f"({', '.join(places)}): for two notions, say which one, as in "
                     f"entry=\"{_source(defined[0].raw)}!<which one>\"; for the same one, keep .idxdef at "
                     "one place and .idx elsewhere", defined[1].page, defined[1].place)
    if any(m for f in files if f["kind"] != SUPPLEMENT for m in marks[f["file"]]):
        for f in files:
            if f["kind"] == "section" and not marks[f["file"]]:
                warn(f"{f['label']} has no mark: no word of this chapter is in the index",
                     f.get("page"), f["label"])
    return warnings
