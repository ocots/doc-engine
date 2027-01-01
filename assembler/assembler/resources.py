"""The resources of a course on its site (#120): the notations, the bibliography and the index.

The three have the source of the PDF: content/notations.toml (notations.py),
content/references.bib, and the marks [text]{.idxdef entry="..."} and [text]{.idx} of the
chapters. This module computes, the filter (render/filters/ocots.lua) only writes:

- a reference has one number in the whole course, on every page and in every document: citeproc
  runs once, on all the keys cited (numeric.csl sorts them by author). The bibliography is in
  references.json, its numbers in numbering.json ("citations"). A key has no colon: [@thm:x] is
  a cross-reference;
- a mark of the index has the anchor idx-<n> on the page of its chapter, n being its rank among
  the marks of the file: the filter counts the same way, before it changes the page. The index
  leads to it for a mark of the text, of a proof or of a solution; for a mark of a statement, to
  the statement, which is what the index names ("Théorème 1.2.3").
"""

from __future__ import annotations

import json
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import quarto
from .free_pages import FreePage
from .tree import (
    COURSE,
    SUPPLEMENT,
    AssemblyError,
    Tree,
    attr,
    brick_kind,
    is_answer,
    read_ast,
    stringify,
    walk,
)

CSL = Path(__file__).with_name("numeric.csl")
INDEX_CLASSES = {"idx": False, "idxdef": True}  # class -> whether it is the definition


# ---------------------------------------------------------------- Markdown

def markdown_text(text: str) -> str:
    """Plain text as Markdown; what is between dollars stays mathematics."""
    parts = text.split("$")
    return "".join(f"${part}$" if i % 2 else re.sub(r"([\\`*_{}\[\]<>#^~|@'\"])", r"\\\1", part)
                   for i, part in enumerate(parts))


def _table_math(text: str) -> str:
    """Mathematics in a cell of a pipe table: a vertical bar would end the cell."""
    return text.replace("\\|", "\\Vert ").replace("|", "\\vert ")


def table_cell(text: str) -> str:
    """Plain text, with its mathematics, in a cell of a pipe table."""
    parts = markdown_text(text).split("$")
    return "$".join(_table_math(p) if i % 2 else p for i, p in enumerate(parts))


def notations_markdown(entries: list[dict], intro: str = "") -> str:
    """The page of notations: the groups of the PDF, in the same order, a table each."""
    groups: dict[str, list[dict]] = {}
    for e in entries:
        groups.setdefault(e["group"], []).append(e)
    out = [markdown_text(intro), ""] if intro else []
    for group, rows in groups.items():
        out += [f"## {markdown_text(group)}", "", "::: {.ocots-notations}", "| | |", "|:---|:-------|"]
        for row in rows:
            out.append(f"| ${_table_math(row['symbol'])}$ | {table_cell(row['description'])} |")
        out += [":::", ""]
    return "\n".join(out)


# ---------------------------------------------------------------- bibliography

@dataclass
class References:
    """The references cited: the number of each key, and the bibliography (pandoc's JSON)."""

    numbers: dict[str, int] = field(default_factory=dict)
    document: dict | None = None
    supplement: list[str] = field(default_factory=list)  # those that the supplement cites


def cited_keys(root: Path, files: list[dict]) -> dict[str, str]:
    """The bibliographic keys cited in these files and their slides -> the first file citing each."""
    keys: dict[str, str] = {}
    names = [f["file"] for f in files] + [f["slides"] for f in files if f.get("slides")]
    for name in names:
        def visit(n, name=name):
            if n.get("t") == "Cite":
                for c in n["c"][0]:
                    if ":" not in c["citationId"]:
                        keys.setdefault(c["citationId"], name)
        walk(read_ast(root / "content" / name), visit)
    return keys


def references(root: Path, tree: Tree, language: str) -> References:
    """Citeproc on every key cited; a key that content/references.bib does not have is an error."""
    keys = cited_keys(root, tree.files)
    if not keys:
        return References()
    bib = root / "content/references.bib"
    if not bib.exists():
        raise AssemblyError(f"{next(iter(keys.values()))}: cites [@{next(iter(keys))}], and there "
                            "is no content/references.bib")
    r = subprocess.run(
        [*quarto.pandoc(), "-f", "markdown", "-t", "json", "--citeproc",
         "--bibliography", str(bib), "--csl", str(CSL), "-M", f"lang={language}"],
        input="---\nnocite: |\n  " + ", ".join(f"@{{{k}}}" for k in sorted(keys)) + "\n---\n",
        capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise AssemblyError(f"content/references.bib: {r.stderr.strip()}")
    document = json.loads(r.stdout)
    order: list[str] = []

    def visit(n):
        if n.get("t") == "Div" and "csl-entry" in attr(n)[1]:
            order.append(attr(n)[0].removeprefix("ref-"))
    walk(document["blocks"], visit)
    unknown = [f"{keys[k]}: [@{k}] is not in content/references.bib"
               for k in sorted(set(keys) - set(order))]
    if unknown:
        raise AssemblyError("\n".join(unknown))
    return References({k: i for i, k in enumerate(order, 1)}, document,
                      sorted(cited_keys(root, [f for f in tree.files if f["kind"] == SUPPLEMENT])))


# ---------------------------------------------------------------- index

@dataclass(frozen=True)
class Mark:
    """An occurrence shown on the site: its entry (levels, each a sort key and a text)."""

    levels: tuple[tuple[str, str], ...]
    definition: bool
    href: str
    place: str  # "Théorème 1.2.3", "Section 1.2"
    synonyms: str = ""  # other words for it, given by the author, for the search


def parse_entry(entry: str) -> tuple[tuple[str, str], ...]:
    """An entry in the syntax of makeindex: key@text, ! before a subentry, " quotes a character."""
    levels, key, text = [], None, ""
    chars = iter(entry)
    for c in chars:
        if c == '"':
            text += next(chars, "")
        elif c == "@" and key is None:
            key, text = text, ""
        elif c == "!":
            levels.append((key or text, text))
            key, text = None, ""
        else:
            text += c
    levels.append((key or text, text))
    return tuple((k.strip(), t.strip()) for k, t in levels)


def marks_of(block, variant: str | None = None, answer: bool = False):
    """The index spans of a block in document order: (span, variant, in an answer)."""
    if isinstance(block, list):
        for x in block:
            yield from marks_of(x, variant, answer)
    elif isinstance(block, dict):
        if block.get("t") == "Div":
            variant = attr(block)[2].get("variant", variant)
            answer = answer or is_answer(block)
        elif block.get("t") == "Span" and INDEX_CLASSES.keys() & set(block["c"][0][1]):
            yield block, variant, answer
        yield from marks_of(block.get("c"), variant, answer)


def index_marks(root: Path, tree: Tree, decisions: dict) -> list[Mark]:
    """The marks of the course that the site shows (`decisions`: those of its view). The
    supplement has an index of its own, in its PDF. The tutorials have none: they are not in the index of the PDF either."""
    out = []
    for f in tree.files:
        if f["kind"] not in COURSE:
            continue
        rank, section = 0, f["label"]
        for block in read_ast(root / "content" / f["file"]):
            header = tree.entries.get(attr(block)[0]) if block["t"] == "Header" else None
            if header and header.kind != "subsection":  # the site does not show its number
                section = header.label
            _, label = brick_kind(block)
            for span, variant, answer in marks_of(block):
                rank += 1
                ident, classes, kvs = span["c"][0]
                d = decisions.get(f"solution:{label}" if answer else label)
                if label and (d is None or d.omit or (variant and variant not in d.variants)):
                    continue  # not on the page: an unpublished solution, another variant
                target = label.split(":", 1)[1] if label and label.startswith("proof:") else label
                e = tree.entries.get(target)
                anchor = ident or f"idx-{rank}"
                if e is None or not e.number:  # the text, or a prose brick
                    e = tree.entries[section]
                elif target == label and not answer and not ident:
                    anchor = label  # the title of the statement, rather than a line inside it
                kvs = dict(kvs)
                entry = kvs.get("entry")
                levels = parse_entry(entry) if entry else ((stringify(span["c"][1]),) * 2,)
                out.append(Mark(levels, "idxdef" in classes,
                                f"{f['page']}#{anchor}", f"{e.name} {e.number}",
                                kvs.get("synonyms", "")))
    return out


def index_entries(marks: list[Mark]) -> list[dict]:
    """The marks as numbering.json has them ("index"), for the search of the site
    (tools/search_index.py). The words: the synonyms, and the sort keys (without accents)."""
    out = []
    for m in marks:
        words = [w.strip() for w in m.synonyms.split(",")]
        words += [key for key, text in m.levels if key != text]
        out.append({"entry": ", ".join(text for _, text in m.levels), "href": m.href,
                    "place": m.place, "definition": m.definition,
                    "words": [w for w in words if w]})
    return out


def _sort_key(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def index_markdown(marks: list[Mark], symbols: str) -> str:
    """The index: a heading per letter, the entries and their subentries, and for each its
    places, the definitions first, in bold."""
    tree: dict = {}
    for m in marks:
        node = {"children": tree}
        for key, text in m.levels:
            node = node["children"].setdefault((_sort_key(key), text), {"children": {}, "marks": []})
        node["marks"].append(m)

    def items(children: dict, depth: int) -> list[str]:
        lines = []
        for (_, text), node in sorted(children.items(), key=lambda kv: kv[0]):
            places: dict[str, str] = {}
            for m in sorted(node["marks"], key=lambda m: not m.definition):
                place = markdown_text(m.place)
                places.setdefault(m.place, f"[**{place}**]({m.href})" if m.definition
                                  else f"[{place}]({m.href})")
            lines.append("    " * depth + "- " + ", ".join([markdown_text(text), *places.values()]))
            lines += items(node["children"], depth + 1)
        return lines

    letters: dict[str, dict] = {}
    for key, node in sorted(tree.items(), key=lambda kv: kv[0]):
        letter = key[0][:1].upper()
        letters.setdefault(letter if letter.isalpha() else symbols, {})[key] = node
    out = []
    for letter, children in letters.items():
        out += [f"## {letter}", "", *items(children, 0), ""]
    return "\n".join(out)


@dataclass
class Resources:
    """What the site shows of them; an empty text has no page."""

    references: References = field(default_factory=References)
    index: str = ""
    marks: list[Mark] = field(default_factory=list)
    notations: str = ""
    contents: str = ""  # contents.py
    activities: str = ""
    activity_list: list[dict] = field(default_factory=list)  # activities.py, for the filter
    formalisation: str = ""  # lean.py
    free_pages: list[FreePage] = field(default_factory=list)  # free_pages.py
