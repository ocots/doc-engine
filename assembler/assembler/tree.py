"""The tree of bricks: read the content through the pandoc JSON AST, and number it.

A brick is a fenced div whose label (identifier) has a known prefix, or a div
with a `proof-of` attribute. Its variants are child divs with a `variant`
attribute; a brick without them has the single variant "full". Statements may
start with a header, their title, shared by all variants.

A tutorial (td) writes no exercise of its own: an exercise of a tutorial lives in a chapter
of the course, with its solution, and the tutorial includes it, `::: {exercise="exo:..."}`,
between its objectives and its "going further" (plain divs `.objectives`, `.further`). In
the tutorial, the included exercises are numbered 1, 2, ... (numbering.json: the file of the
tutorial, "exercises"); in the course, they keep their number.

An exercise holds its solution: an `::: answer` div after each question it answers (in
the item of the numbered list of questions), or at the top level of the exercise (an
answer to its statement, or the whole solution of an exercise without questions). The
assembler makes of them the brick solution:exo:..., published or not as the other
solutions; each document places them (the poly after the exercise or at its end, a
tutorial after each question). The answers of a translation are those of its original.
An answer may have a short version, as a proof: its child divs `{variant="short"}` and
`{variant="full"}`. An answer without them is shown whole in both versions of the solution.

A translation of a file is the file of the same name with the language before its suffix
(1-suites/suites.en.qmd for 1-suites/suites.qmd). It has the same skeleton, checked: the same
headers, bricks (with their variants), labelled equations and inclusions, in the same
order, so that every language has the same numbers. A file without its translation is
given in its original language (`untranslated`).

A statement may be linked to Lean declarations, once: `lean="Name1 Name2"`. Its child div
`{variant="lean-note"}` says what the formal statement does not cover (other hypotheses, a
partial formalisation); it is not a variant a view can choose, and may stand next to the
content of the brick without the other variants being divs.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import proglang, quarto

# Kind of a brick, from the prefix of its label: kind, display name, counter.
PREFIXES = {
    "def": ("definition", "Definition", "theorem"),
    "thm": ("theorem", "Theorem", "theorem"),
    "prop": ("proposition", "Proposition", "theorem"),
    "cor": ("corollary", "Corollary", "theorem"),
    "lem": ("lemma", "Lemma", "theorem"),
    "rem": ("remark", "Remark", "remark"),
    "exa": ("example", "Example", "example"),
    "fig": ("figure", "Figure", "figure"),
    "exo": ("exercise", "Exercise", "exercise"),
    "p": ("prose", "", None),
}
STATEMENTS = {"definition", "theorem", "proposition", "corollary", "lemma"}
NUMBERED = STATEMENTS | {"remark", "example", "figure", "exercise"}

# Category of a kind, as used by the views.
CATEGORY = {k: "statement" for k in STATEMENTS} | {
    "remark": "remark", "example": "example", "figure": "figure",
    "prose": "prose", "proof": "proof", "exercise": "exercise", "solution": "solution",
}
# The kinds of the files of structure.toml that are documents of their own, numbered apart:
# tutorials, practical works and exams (exams.py).
DOCUMENTS = ("td", "tp", "exam")
# The attribute of a div of a tutorial that includes an exercise of the course.
INCLUDE = "exercise"
ACTIVITY = "activity"
# A brick that belongs to another one: its attribute, its kind.
ATTACHED = {"proof-of": "proof", "solution-of": "solution"}
# The class of the divs of an exercise that answer it: its solution.
ANSWER = "answer"

LEAN_NOTE = "lean-note"
# An exemption of a rule of the conventions, before the blocks it concerns:
# <!-- ocots-lint: ignore P5 — the reason -->
IGNORE_RE = re.compile(r"<!--\s*ocots-lint:\s*ignore\s+(\w+)\s*(.*?)\s*-->", re.DOTALL)
LEAN_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_'!?.]*$")
LABEL_RE = re.compile(r"^[a-z]+:[A-Za-z0-9:_-]+$")
EQ_LABEL_RE = re.compile(r"\\label\{(eq:[^}]+)\}")


class AssemblyError(Exception):
    """An error in the content: the assembly stops."""


class Warning_(str):
    """A warning, with the page it concerns (None: the whole publication)."""

    page: str | None
    # a file without its translation: the language and the file, for ./build to group them
    untranslated: str | None
    file: str | None

    def __new__(cls, text: str, page: str | None = None, untranslated: str | None = None,
                file: str | None = None):
        w = str.__new__(cls, text)
        w.page, w.untranslated, w.file = page, untranslated, file
        return w


@dataclass
class Brick:
    label: str
    kind: str
    file: str
    page: str
    section: str | None
    variants: list[str]
    title: str = ""
    # labels cited, per variant (the title counts for every variant)
    refs: dict[str, set[str]] = field(default_factory=dict)
    target: str | None = None  # for a proof or a solution: the label of what it belongs to
    figure: dict | None = None  # for a figure: its files (see figures.py)
    lean: list[str] = field(default_factory=list)  # Lean declarations of a statement
    lean_note: bool = False     # a lean-note child div
    # an example attached to a statement, and the hypotheses a statement names (models.py)
    of: str | None = None
    drops: str | None = None
    place: str | None = None
    hypotheses: dict[str, str] = field(default_factory=dict)

    @property
    def category(self) -> str:
        return CATEGORY[self.kind]

    @property
    def numbered(self) -> bool:
        return self.kind in NUMBERED and self.place != "collection"


@dataclass
class Entry:
    """A numbered object, or a header: what a reference resolves to."""

    label: str
    kind: str
    name: str
    number: str
    counter: str | None
    value: int | None
    page: str
    file: str


@dataclass
class Tree:
    bricks: list[Brick]
    entries: dict[str, Entry]
    files: list[dict]          # {file, page, kind: "part"|"section"|..., label, title, short, status}
    loose_refs: dict[str, set[str]]  # file -> labels cited outside bricks
    # file -> the sequence of its blocks, for the rules of the conventions (conventions.py):
    # ("brick", label), ("text", ""), ("header", label), ("ignore", "P5 reason")
    flow: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    activities: dict[str, str] = field(default_factory=dict)  # placed in the text -> file


# ---------------------------------------------------------------- pandoc AST

# A Quarto code cell (```{julia}) is not a pandoc code block: pandoc reads its fence as
# text, up to the next one. The assembler reads it as a code block of its language.
CELL_FENCE = re.compile(r"^(\s*`{3,})\{([A-Za-z][\w-]*)([^}]*)\}", re.MULTILINE)


# what pandoc says of a block without its closing fence, which it closes at the end of the file
UNCLOSED = re.compile(r"Div at line (\d+) column \d+ unclosed")


def read_ast(path: Path) -> list:
    try:
        blocks = json.loads(_pandoc_json(CELL_FENCE.sub(r"\1{.\2\3}", path.read_text())))["blocks"]
        walk(blocks, check_prefix)
    except AssemblyError as e:
        raise AssemblyError(f"{path.name}: {e}") from None
    return blocks


def check_prefix(node: dict) -> None:
    """Refuse a div whose label has a prefix that names no kind of block: it would be left in
    the text as a plain div, without number nor message."""
    if node.get("t") != "Div" or ":" not in (ident := attr(node)[0]):
        return
    prefix = ident.split(":", 1)[0]
    if prefix == "ex":  # the prefix of an example until v0.1.0
        raise AssemblyError(f"{ident}: an example is exa:..., an exercise exo:...")
    if prefix not in PREFIXES:
        raise AssemblyError(f"{ident}: unknown prefix '{prefix}:'; the prefixes of a block are "
                            + ", ".join(f"{p}:" for p in PREFIXES))


@lru_cache(maxsize=None)
def _pandoc_json(text: str) -> str:
    """Pandoc's JSON of a text, read once per run (the tree, the slides and the resources read
    the same files)."""
    r = subprocess.run(
        [*quarto.pandoc(), "-f", "markdown", "-t", "json"],
        input=text, check=True, capture_output=True, text=True,
    )
    if m := UNCLOSED.search(r.stderr):
        raise AssemblyError(f"the block opened at line {m[1]} is not closed (:::)")
    return r.stdout


def attr(block: dict) -> tuple[str, list[str], dict[str, str]]:
    ident, classes, kvs = block["c"][0] if block["t"] == "Div" else block["c"][1]
    return ident, classes, dict(kvs)


def stringify(inlines: list) -> str:
    out = []
    for i in inlines:
        t = i["t"]
        if t == "Str":
            out.append(i["c"])
        elif t in ("Space", "SoftBreak", "LineBreak"):
            out.append(" ")
        elif t == "Math":
            out.append("$" + i["c"][1] + "$")
        elif t in ("Emph", "Strong", "SmallCaps", "Underline", "Strikeout"):
            out.append(stringify(i["c"]))
        elif t in ("Span", "Link", "Quoted", "Cite"):
            out.append(stringify(i["c"][-1] if t != "Quoted" else i["c"][1]))
    return "".join(out)


def walk(node, visit):
    """Call visit on every dict node of a pandoc AST fragment, depth first."""
    if isinstance(node, dict):
        visit(node)
        if "c" in node:
            walk(node["c"], visit)
    elif isinstance(node, list):
        for x in node:
            walk(x, visit)


def is_answer(node) -> bool:
    return isinstance(node, dict) and node.get("t") == "Div" and ANSWER in attr(node)[1]


def activities_in(fragment) -> list[str]:
    """The activities placed in a fragment (assembler/activities.py), in order."""
    found: list[str] = []
    walk(fragment, lambda n: found.append(attr(n)[2][ACTIVITY])
         if n.get("t") == "Div" and ACTIVITY in attr(n)[2] else None)
    return found


def answers_in(fragment) -> list:
    """The answer divs of a fragment, in order."""
    found: list = []
    walk(fragment, lambda n: found.append(n) if is_answer(n) else None)
    return found


def without_answers(fragment):
    """A copy of a fragment without its answer divs."""
    if isinstance(fragment, list):
        return [without_answers(x) for x in fragment if not is_answer(x)]
    if isinstance(fragment, dict):
        return {k: without_answers(v) for k, v in fragment.items()}
    return fragment


def cited_labels(fragment) -> set[str]:
    found: set[str] = set()

    def visit(n):
        if n.get("t") == "Cite":
            for c in n["c"][0]:
                if ":" in c["citationId"]:
                    found.add(c["citationId"])
    walk(fragment, visit)
    return found


def equation_labels(fragment) -> list[str]:
    found: list[str] = []

    def visit(n):
        if n.get("t") == "Math" and n["c"][0]["t"] == "DisplayMath":
            found.extend(EQ_LABEL_RE.findall(n["c"][1]))
    walk(fragment, visit)
    return found


def stray_fences(blocks: list) -> int:
    """Fences `:::` read as text: a fenced div must follow a blank line, or it is not a div."""
    found = []

    def visit(n):
        if n.get("t") == "Str" and n["c"].startswith(":::"):
            found.append(n)
    walk(blocks, visit)
    return len(found)


# ---------------------------------------------------------------- bricks

def brick_kind(block: dict) -> tuple[str | None, str | None]:
    """(kind, label) of a div, or (None, None) if it is not a brick."""
    if block["t"] != "Div":
        return None, None
    ident, _, kvs = attr(block)
    for key, kind in ATTACHED.items():
        if key in kvs:
            return kind, f"{kind}:{kvs[key]}"
    prefix = ident.split(":", 1)[0] if ":" in ident else None
    if prefix in PREFIXES:
        return PREFIXES[prefix][0], ident
    return None, None


def split_brick(block: dict, label: str) -> tuple[list, dict[str, list]]:
    """Title inlines and {variant: blocks} of a brick (the lean-note included)."""
    content = block["c"][1]
    title: list = []
    if content and content[0]["t"] == "Header":
        title, content = content[0]["c"][2], content[1:]
    notes = [b for b in content if b["t"] == "Div" and attr(b)[2].get("variant") == LEAN_NOTE]
    if len(notes) > 1:
        raise AssemblyError(f"{label}: variant '{LEAN_NOTE}' appears twice")
    if notes:
        content = [b for b in content if b is not notes[0]]
        if equation_labels(notes[0]["c"][1]):
            raise AssemblyError(f"{label}: a labelled equation cannot be inside a variant")
        if not any(b["t"] == "Div" and "variant" in attr(b)[2] for b in content):
            return title, {"full": content, LEAN_NOTE: notes[0]["c"][1]}
    variant_divs = [b for b in content if b["t"] == "Div" and "variant" in attr(b)[2]]
    if not variant_divs:
        return title, {"full": content}
    if len(variant_divs) != len(content):
        raise AssemblyError(f"{label}: a brick with variants contains only variant blocks")
    variants: dict[str, list] = {}
    for d in variant_divs:
        name = attr(d)[2]["variant"]
        if name in variants:
            raise AssemblyError(f"{label}: variant '{name}' appears twice")
        if equation_labels(d["c"][1]):
            raise AssemblyError(f"{label}: a labelled equation cannot be inside a variant")
        variants[name] = d["c"][1]
    if notes:
        variants[LEAN_NOTE] = notes[0]["c"][1]
    return title, variants


def answer_variants(answer: dict, label: str) -> dict[str, list]:
    """{variant: blocks} of an answer: "full" alone, or "short" and "full"."""
    where = f"{label}, an answer"
    if not any(b["t"] == "Div" and "variant" in attr(b)[2] for b in answer["c"][1]):
        return {"full": answer["c"][1]}
    title, variants = split_brick(answer, where)
    if title:
        raise AssemblyError(f"{where}: a brick with variants contains only variant blocks")
    if set(variants) != {"short", "full"}:
        raise AssemblyError(f"{where}: its variants are short and full, both "
                            f"(has {', '.join(variants)})")
    return variants


def solution_refs(answers: list, label: str) -> dict[str, set[str]]:
    """The labels cited by each variant of a solution: "short" exists as soon as one answer
    has it, the other answers being whole in it."""
    each = [answer_variants(a, label) for a in answers]
    names = ["short", "full"] if any("short" in v for v in each) else ["full"]
    return {name: cited_labels([v.get(name, v["full"]) for v in each]) for name in names}


def page_of(label: str) -> str:
    return label.replace(":", "-") + ".html"


# ---------------------------------------------------------------- the tree

def roman(n: int) -> str:
    out = ""
    for v, s in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            out, n = out + s, n - v
    return out


def translated(file: str, language: str) -> str:
    """The name of the translation of a content file: suites.qmd -> suites.en.qmd."""
    p = Path(file)
    return str(p.with_name(f"{p.stem}.{language}{p.suffix}"))


def skeleton(blocks: list) -> list[str]:
    """What a translation keeps: headers, bricks with their variants, their Lean declarations and
    their models, labelled equations, inclusions of exercises, questions, in order."""
    from . import exams, models, quiz
    out: list[str] = []
    for b in blocks:
        if b["t"] == "Header":
            out.append(f"header {'#' * b['c'][0]} {attr(b)[0]}".rstrip())
            continue
        kind, label = brick_kind(b)
        if kind:
            _, variants = split_brick(b, label)
            answers = [", ".join(answer_variants(a, label)) for a in answers_in(b)]
            versions = [f"answer {i} ({v})" for i, v in enumerate(answers, 1) if v != "full"]
            # what attaches the examples to the statements is the same in every language
            keys = [f"{k}={attr(b)[2][k]}" for k in ("lean", *models.KEYS) if k in attr(b)[2]]
            keys += [f"hyp={name}" for name in models.hypotheses(b, label)]
            keys += exams.points_in(b)
            out.append(" ".join([f"{label} ({', '.join(variants)})",
                                 *([f"answers={len(answers)}"] if answers else []),
                                 *versions, *keys]))
        elif b["t"] == "Div" and INCLUDE in attr(b)[2]:
            out.append(f"{INCLUDE} {attr(b)[2][INCLUDE]}")
        elif b["t"] == "Div" and exams.INSTRUCTIONS in attr(b)[1]:
            out.append(exams.INSTRUCTIONS)
        elif quiz.is_quiz(b):
            out.append(quiz.summary(b))
        out += [f"equation {e}" for e in equation_labels(b)]
    return out


def check_translation(root: Path, original: str, translation: str):
    a = skeleton(read_ast(root / "content" / original))
    b = skeleton(read_ast(root / "content" / translation))
    if a == b:
        return
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            raise AssemblyError(f"{translation}: not the skeleton of {original}: "
                                f"'{y}' where the original has '{x}' (item {i + 1})")
    longer, shorter = (original, translation) if len(a) > len(b) else (translation, original)
    extra = (a if len(a) > len(b) else b)[min(len(a), len(b))]
    raise AssemblyError(f"{translation}: not the skeleton of {original}: {longer} goes on "
                        f"with '{extra}', {shorter} stops")


def check_structure(structure: dict) -> None:
    """The settings of structure.toml that decide what is published, checked for every edition:
    a misspelt one must not leave a file out silently. Those of an exam: exams.declared."""
    parts = structure.get("part", [])
    entries = [*structure.get("section", []), *parts,
               *(s for part in parts for s in part.get("section", [])),
               *(t for kind in DOCUMENTS if kind != "exam" for t in structure.get(kind, []))]
    for e in entries:
        if "status" not in e:
            raise AssemblyError(f"{e['file']}: status is missing: 'published' or 'draft'")
        for key in ("status", "solutions"):
            if e.get(key, "draft") not in ("published", "draft"):
                raise AssemblyError(f"{e['file']}: {key} '{e[key]}' is not 'published' or 'draft'")


def build_tree(root: Path, structure: dict, edition: str, names: dict | None = None,
               division: str = "section", translation: str | None = None) -> Tree:
    """Read the files of the edition in order, collect the bricks and number them.

    `translation`: the language of a translation; each file is read from its translation,
    checked, or in its original language when it has none.
    `names` gives the name of each kind of object in the language of the work (lang.py);
    `division` is what a file of structure.toml is: a "section" (an article) or a
    "chapter" (a course: \\chapter in LaTeX, its headers ## are its sections). The files
    may be grouped in parts ([[part]]) or stand at the top level ([[section]]).
    """
    from . import exams, models, quiz
    from .lang import NAMES
    names = names or NAMES["en"]
    if division not in ("section", "chapter"):
        raise AssemblyError(f"content/metadata.toml: division '{division}' is not "
                            "'section' or 'chapter'")
    check_structure(structure)
    # the LaTeX counters of the two levels of headers of a file
    top, sub = ("chapter", "section") if division == "chapter" else ("section", "subsection")
    files: list[dict] = []

    def chapter(s: dict, kind: str = "section") -> dict:
        # the solutions of the exercises of a chapter: in the public edition by default
        # (solutions = "draft": the teachers' edition only)
        solutions = s.get("solutions", "published")
        out = {"file": s["file"], "label": s["id"], "kind": kind, "status": s["status"],
               "short": s.get("short", ""), "solutions": solutions,
               "with_solutions": edition == "dev" or solutions == "published"}
        if s.get("slides"):  # the slides of the chapter, a file of their own (slides.py)
            if not (root / "content" / s["slides"]).exists():
                raise AssemblyError(f"{s['file']}: no slides file content/{s['slides']}")
            out["slides"] = s["slides"]
        return out

    for s in structure.get("section", []):
        if edition == "dev" or s["status"] == "published":
            files.append(chapter(s))
    # Tutorials (td), practical works (tp) and exams: documents of their own, after the course.
    tds: list[dict] = []
    for kind in DOCUMENTS:
        for t in structure.get(kind, []):
            exam = {}
            if kind == "exam":  # checked even when it is a draft, which it is by default
                exam, t = exams.declared(t), {"status": "draft", **t}
            if edition == "dev" or t["status"] == "published":
                # their solutions are in the public edition only when published
                solutions = edition == "dev" or t.get("solutions", "draft") == "published"
                entry = {"file": t["file"], "label": t["id"], "kind": kind,
                         "status": t["status"], "short": t.get("short", ""),
                         "solutions": "published" if t.get("solutions") == "published"
                         else "draft", "with_solutions": solutions, **exam}
                if kind == "tp":
                    entry["programming-languages"] = proglang.declared(
                        t.get("programming-languages"), t["file"])
                elif "programming-languages" in t:
                    raise AssemblyError(f"{t['file']}: programming-languages is for "
                                        "a practical work (tp)")
                tds.append(entry)
    if files and structure.get("part"):
        raise AssemblyError("content/structure.toml: sections at the top level and parts "
                            "cannot be mixed")
    for part in structure.get("part", []):
        sections = [s for s in part.get("section", [])
                    if edition == "dev" or s["status"] == "published"]
        if edition != "dev" and part["status"] != "published":
            continue
        files.append(chapter(part, "part"))
        for s in sections:
            files.append(chapter(s))
    files += tds

    for f in files:
        if not (root / "content" / f["file"]).exists():
            raise AssemblyError(f"content/structure.toml: no file content/{f['file']}")

    if translation:
        for f in files:
            tr = translated(f["file"], translation)
            if (root / "content" / tr).exists():
                check_translation(root, f["file"], tr)
                f["translation-of"], f["file"] = f["file"], tr
            else:
                f["untranslated"] = True
            if f.get("slides"):  # the slides: translated on their own
                tr = translated(f["slides"], translation)
                if (root / "content" / tr).exists():
                    f["slides-of"], f["slides"] = f["slides"], tr

    # The exercises the tutorials include. A tutorial whose solutions are published
    # publishes theirs, even when their chapter keeps its own solutions for the teachers.
    asts = {f["file"]: read_ast(root / "content" / f["file"]) for f in files}
    published_solutions: set[str] = set()
    for f in tds:
        if f["kind"] == "td" and f["solutions"] == "published":
            published_solutions |= {attr(b)[2][INCLUDE] for b in asts[f["file"]]
                                    if b["t"] == "Div" and INCLUDE in attr(b)[2]}

    c = dict(part=0, section=0, subsection=0, theorem=0, remark=0, example=0,
             equation=0, figure=0, exercise=0, td=0, tp=0, exam=0)
    entries: dict[str, Entry] = {}
    bricks: list[Brick] = []
    loose_refs: dict[str, set[str]] = {}
    flows: dict[str, list[tuple[str, str]]] = {}
    placed: dict[str, str] = {}

    def add(entry: Entry):
        if entry.label in entries:
            raise AssemblyError(f"label defined twice: {entry.label}")
        entries[entry.label] = entry

    for f in files:
        blocks = asts[f["file"]]
        if stray_fences(blocks):
            raise AssemblyError(f"{f['file']}: a line ':::' is read as text: a fenced div "
                                "must be preceded by a blank line")
        if f["kind"] == "tp":
            languages = f["programming-languages"]
            stem = f["label"].replace(":", "-")
            f["programming-pages"] = {x: f"{stem}-{x}.html" for x in languages}
            page = f["programming-pages"][languages[0]]
            proglang.validate_source((root / "content" / f["file"]).read_text(),
                                     languages, f["file"])
        else:
            page = page_of(f["label"])
        f["page"] = page
        loose: set[str] = set()
        flow: list[tuple[str, str]] = []
        flows[f["file"]] = flow
        section_label: str | None = None

        def number_equations(fragment, file=f["file"]):
            for lab in equation_labels(fragment):
                c["equation"] += 1
                add(Entry(lab, "equation", "", f"{c['section']}.{c['equation']}",
                          "equation", c["equation"], page, file))

        is_td = f["kind"] in DOCUMENTS
        if f["kind"] == "td":
            f["exercises"] = {}
        if f["kind"] == "exam":
            f.update(exams.read(f["file"], blocks))
        else:
            exams.refuse_points(f["file"], blocks)
        if is_td:  # a tutorial is a document of its own: numbered apart
            saved = dict(c)
            c.update(section=0, subsection=0, theorem=0, remark=0, example=0, equation=0,
                     exercise=0)
        for b in blocks:
            if b["t"] == "Header":
                flow.append(("header", attr(b)[0]))
            elif b["t"] == "RawBlock" and IGNORE_RE.search(b["c"][1]):
                m = IGNORE_RE.search(b["c"][1])
                flow.append(("ignore", f"{m.group(1)} {m.group(2)}".strip()))
            elif (brick_kind(b)[0] is None and b["t"] != "RawBlock"
                  and not activities_in(b)):  # an activity is on the site only: no text
                flow.append(("text", ""))
            if b["t"] == "Header" and is_td:
                ident, _, _ = attr(b)
                level = b["c"][0]
                if level == 1:
                    kind = f["kind"]
                    if ident != f["label"]:
                        raise AssemblyError(f"{f['file']}: the title must be "
                                            f"{{#{f['label']}}}")
                    c[kind] += 1
                    f.setdefault("number", str(c[kind]))  # an exam: its year and its session
                    add(Entry(ident, kind, names[kind], f["number"], None, None, page,
                              f["file"]))
                    f["title"] = stringify(b["c"][2])
                elif level == 2:  # its sections: \section of the class ocots-td; an exam: its parts
                    c["section"] += 1
                    add(Entry(ident, "section", names["part" if f["kind"] == "exam" else "section"], str(c["section"]), "section",
                              c["section"], page, f["file"]))
                continue
            if b["t"] == "Header":
                ident, _, _ = attr(b)
                level = b["c"][0]
                if level == 1 and f["kind"] == "part":
                    c["part"] += 1
                    add(Entry(ident, "part", names["part"], roman(c["part"]), "part", c["part"],
                              page, f["file"]))
                    f["title"] = stringify(b["c"][2])
                elif level == 1:
                    c["section"] += 1
                    c.update(subsection=0, theorem=0, remark=0, example=0, equation=0,
                             exercise=0)
                    if division == "chapter":  # the figures of a book: per chapter
                        c["figure"] = 0
                    add(Entry(ident, "section", names[division], str(c["section"]), top,
                              c["section"], page, f["file"]))
                    f["title"] = stringify(b["c"][2])
                    f["number"] = str(c["section"])
                    section_label = ident
                elif level == 2:
                    c["subsection"] += 1
                    if division == "chapter":  # as the template: Théorème 1.2.3 in a book
                        c.update(theorem=0, remark=0, example=0, exercise=0)
                    add(Entry(ident, "section", names["section"],
                              f"{c['section']}.{c['subsection']}", sub, c["subsection"], page,
                              f["file"]))
                if f["kind"] == "part" and level == 1 and ident != f["label"]:
                    raise AssemblyError(f"{f['file']}: the part header must be {f['label']}")
                continue

            for name in activities_in(b):
                if b["t"] != "Div" or attr(b)[2].get(ACTIVITY) != name:
                    raise AssemblyError(f"{f['file']}: activity {name}: placed between the "
                                        "blocks of a chapter, not inside one")
                if not b["c"][1]:
                    raise AssemblyError(f"{f['file']}: activity {name}: a sentence must bring it")
                if name in placed:
                    raise AssemblyError(f"{f['file']}: activity {name}: placed twice")
                placed[name] = f["file"]
            kind, label = brick_kind(b)
            if quiz.quizzes_in(b):
                if kind or not quiz.is_quiz(b):
                    raise AssemblyError(f"{f['file']}: a quiz is placed between the blocks of a "
                                        "chapter, not inside one")
                if f["kind"] in DOCUMENTS:
                    raise AssemblyError(f"{f['file']}: a quiz is in a chapter or its slides, not "
                                        "in a tutorial, a practical work or an exam")
                about = quiz.check(f["file"], b)
                loose |= cited_labels(b) | ({about} if about else set())
                number_equations(b)
                continue
            if kind is None and b["t"] == "Div" and INCLUDE in attr(b)[2]:
                target = attr(b)[2][INCLUDE]
                if f["kind"] != "td":
                    raise AssemblyError(f"{f['file']}: only a tutorial includes an exercise "
                                        f"({target})")
                if b["c"][1]:
                    raise AssemblyError(f"{f['file']}: the inclusion of {target} is empty: the "
                                        "exercise is written in its chapter")
                e = entries.get(target)
                if e is None or e.kind != "exercise":
                    known = target in _labels_of_drafts(root, structure, asts)
                    raise AssemblyError(
                        f"{f['file']}: {target} is not an exercise of the course"
                        + (" in this edition (its chapter is a draft)" if known else ""))
                if target in f["exercises"]:
                    raise AssemblyError(f"{f['file']}: {target} is included twice")
                f["exercises"][target] = len(f["exercises"]) + 1
                flow.append(("brick", target))
                continue
            if f["kind"] == "td" and kind in ("exercise", "solution"):
                target = label.split(":", 1)[1] if kind == "solution" else label
                raise AssemblyError(
                    f"{f['file']}: {label}: an exercise of a tutorial is also in the course. "
                    f"Write it, with its solution, in a chapter, and include it here: "
                    f'::: {{{INCLUDE}="{target}"}}')
            if kind == "solution":
                raise AssemblyError(
                    f"{f['file']}: {label}: a solution is written in its exercise, as "
                    f"::: {ANSWER} divs after the questions they answer")
            if kind is None and answers_in(b):
                raise AssemblyError(f"{f['file']}: an ::: {ANSWER} div outside an exercise")
            if kind not in (None, "exercise") and answers_in(b):
                raise AssemblyError(f"{label}: only an exercise has ::: {ANSWER} divs")
            if kind is None:
                loose |= cited_labels(b)
                number_equations(b)
                if b["t"] == "Div" and any(brick_kind(x)[0] for x in b["c"][1]):
                    raise AssemblyError(f"{f['file']}: a brick inside a plain div")
                continue

            if (kind == "solution" and not f.get("with_solutions", True)
                    and label.split(":", 1)[1] not in published_solutions):
                continue  # not in this edition: the students' one
            model = models.attachment(b, kind, label)
            collected = model.get("place") == "collection"
            hyps = models.hypotheses(b, label)
            if hyps and kind not in STATEMENTS:
                raise AssemblyError(f"{label}: only a statement names its hypotheses (.hyp)")
            if collected and equation_labels(b):
                raise AssemblyError(f"{label}: an example of the collection takes no number, nor "
                                    "do its equations: no \\label in it")
            if not collected:  # the collection is not in the text
                flow.append(("brick", label))
            title, variants = split_brick(b, label)
            for blocks_ in variants.values():
                if any(brick_kind(x)[0] for x in blocks_):
                    raise AssemblyError(f"{label}: a brick cannot contain another brick")
            answers = answers_in(b) if kind == "exercise" else []
            if answers and list(variants) != ["full"]:
                raise AssemblyError(f"{label}: an exercise with answers has no variants; "
                                    "the short version of a solution is written in each answer")
            if any(answers_in(a["c"][1]) for a in answers):
                raise AssemblyError(f"{label}: an answer inside an answer")
            refs = {v: cited_labels(without_answers(bl)) | cited_labels(title)
                    for v, bl in variants.items()}
            figure = None
            if kind == "figure":
                from .figures import figure_files
                if list(variants) != ["full"]:
                    raise AssemblyError(f"{label}: the variants of a figure are its "
                                        "renderings; its caption has no variants")
                figure = figure_files(root, label)
                renderings = ["static"] + (["interactive"] if "ojs" in figure else [])
                refs = {v: refs["full"] for v in renderings}
                variants = dict.fromkeys(renderings)
            lean = attr(b)[2].get("lean", "").split()
            lean_note = LEAN_NOTE in variants
            if (lean or lean_note) and kind not in STATEMENTS and not model:
                raise AssemblyError(f"{label}: only a statement, or a model of one (of=...), can "
                                    "be linked to Lean")
            if lean_note and not lean:
                raise AssemblyError(f"{label}: a {LEAN_NOTE} without lean declarations")
            for name in lean:
                if not LEAN_NAME_RE.match(name):
                    raise AssemblyError(f"{label}: '{name}' is not a Lean name")
            if len(set(lean)) != len(lean):
                raise AssemblyError(f"{label}: a Lean declaration is given twice")
            variants.pop(LEAN_NOTE, None)
            brick = Brick(label, kind, f["file"], page, section_label, list(variants),
                          title=stringify(title), refs=refs,
                          target=label.split(":", 1)[1] if kind in ("proof", "solution")
                          else None,
                          figure=figure, lean=lean, lean_note=lean_note, of=model.get("of"),
                          drops=model.get("drops"), place=model.get("place"), hypotheses=hyps)
            bricks.append(brick)
            # its answers: the brick of its solution, when this edition has it
            if answers and (f.get("with_solutions", True)
                            or label in published_solutions):
                flow.append(("brick", f"solution:{label}"))
                refs = solution_refs(answers, label)
                bricks.append(Brick(f"solution:{label}", "solution", f["file"], page,
                                    section_label, list(refs), refs=refs, target=label))
            if brick.numbered:
                kind_, _, counter = PREFIXES[label.split(":", 1)[0]]
                name = names[kind_]
                c[counter] += 1
                within = (f"{c['section']}.{c['subsection']}" if division == "chapter"
                          else str(c["section"]))
                number = ((f"{c['section']}.{c['figure']}" if division == "chapter"
                           else str(c["figure"])) if counter == "figure"  # a book: 1.2
                          else str(c[counter]) if is_td  # Exercice 3 of a tutorial
                          else f"{within}.{c[counter]}")
                add(Entry(label, kind, name, number, counter, c[counter], page, f["file"]))
            elif kind == "prose":
                add(Entry(label, "prose", "", "", None, None, page, f["file"]))
            number_equations(b)
        loose_refs[f["file"]] = loose
        if is_td:
            if "title" not in f:
                raise AssemblyError(f"{f['file']}: a tutorial starts with its title "
                                    f"# ... {{#{f['label']}}}")
            counts = {k: c[k] for k in DOCUMENTS}
            c.clear()
            c.update(saved)
            c.update(counts)

    models.check(bricks)
    tree = Tree(bricks, entries, files, loose_refs, flows, placed)
    exams.check_paper(tree)
    return tree


def _labels_of_drafts(root: Path, structure: dict, asts: dict) -> set[str]:
    """The exercises of the chapters left out of this edition, for a clearer error."""
    found: set[str] = set()
    for s in structure.get("section", []) + [x for p in structure.get("part", [])
                                             for x in p.get("section", [])]:
        if s["file"] not in asts:
            found |= {brick_kind(b)[1] for b in read_ast(root / "content" / s["file"])
                      if brick_kind(b)[0] == "exercise"}
    return found
