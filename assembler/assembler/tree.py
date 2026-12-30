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
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import quarto, vocabulary

# Kind of a brick, from the prefix of its label: kind, display name, counter.
PREFIXES = {
    "def": ("definition", "Definition", "theorem"),
    "thm": ("theorem", "Theorem", "theorem"),
    "prop": ("proposition", "Proposition", "theorem"),
    "cor": ("corollary", "Corollary", "theorem"),
    "lem": ("lemma", "Lemma", "theorem"),
    "hyp": ("assumption", "Assumption", "assumption"),
    "rem": ("remark", "Remark", "remark"),
    "exa": ("example", "Example", "example"),
    "fig": ("figure", "Figure", "figure"),
    "exo": ("exercise", "Exercise", "exercise"),
    "p": ("prose", "", None),
}
# What can have a proof, a statement in Lean or models: an assumption has none of them.
STATEMENTS = {"definition", "theorem", "proposition", "corollary", "lemma"}
NUMBERED = STATEMENTS | {"assumption", "remark", "example", "figure", "exercise"}

# Category of a kind, as used by the views.
CATEGORY = {k: "statement" for k in STATEMENTS} | {
    "assumption": "statement",  # a view that shows a theorem shows what it assumes
    "remark": "remark", "example": "example", "figure": "figure",
    "prose": "prose", "proof": "proof", "exercise": "exercise", "solution": "solution",
}
# The kinds of the files of structure.toml that are documents of their own, numbered apart:
# tutorials, practical works and exams (exams.py).
DOCUMENTS = ("td", "tp", "exam")
# The files of the course itself: its parts and its chapters.
COURSE = ("part", "section")
# The chapters of the supplement, a second PDF numbered A, B, C: longer proofs, reminders. They
# have no page on the site, so what leads to them leads to that PDF.
SUPPLEMENT = "supplement"
SUPPLEMENT_PDF = "complements"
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
    """A message on the content, a warning most often, with the page it concerns (None: the
    whole publication) and its place, for out/internal/checks.json (checks.py)."""

    page: str | None
    # a file without its translation: the language and the file, for ./build to group them
    untranslated: str | None
    file: str | None   # from the root of the repository
    label: str | None

    def __new__(cls, text: str, page: str | None = None, untranslated: str | None = None,
                file: str | None = None, label: str | None = None):
        w = str.__new__(cls, text)
        w.page, w.untranslated, w.file, w.label = page, untranslated, file, label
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
    title: str | None = None  # for a subsection: what a reference on the site says


@dataclass
class Tree:
    bricks: list[Brick]
    entries: dict[str, Entry]
    files: list[dict]          # {file, page, kind: "part"|"section"|"supplement"|..., label, title, short, status}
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


@contextmanager
def in_file(file: str) -> Iterator[None]:
    """An error raised here names the file."""
    try:
        yield
    except AssemblyError as e:
        text = str(e)
        raise AssemblyError(text if text.startswith(file) else f"{file}: {text}") from None


def content_name(path: Path) -> str:
    """The name of a file as structure.toml gives it: its path in content/."""
    folders = path.parts[:-1]
    if "content" not in folders:
        return path.name
    return "/".join(path.parts[len(folders) - folders[::-1].index("content"):])


def read_ast(path: Path) -> list:
    text = CELL_FENCE.sub(r"\1{.\2\3}", path.read_text())
    with in_file(content_name(path)):
        blocks = json.loads(_pandoc_json(text))["blocks"]
        walk(blocks, check_prefix)
        walk(blocks, check_words)
        walk(blocks, check_citations)
        check_dollars(blocks, text)
    return blocks


def check_words(node: dict) -> None:
    """Refuse a label that pandoc does not read as one, and a misspelt class or attribute: the
    block would be left in the text as a plain one, without number nor message."""
    if node.get("t") not in ("Div", "Header", "Span"):
        return
    ident, classes, kvs = node["c"][0] if node["t"] == "Span" else attr(node)
    if node["t"] == "Div":
        for word in classes:  # ::: {rem:x}, ::: rem:x, ::: {#rem:x
            name = word.strip("{}#")
            if word[0] in "{#" or name.split(":", 1)[0] in PREFIXES and ":" in name:
                raise AssemblyError(f"'::: {word}' is not the opening of a block: write "
                                    + (f"::: {{#{name}}}" if ":" in name
                                       else "::: {#label} or ::: {.class}"))
    if node["t"] != "Span" and ":" in ident and not LABEL_RE.match(ident):
        raise AssemblyError(f"'{ident}' is not a label: after the prefix, a name of letters "
                            "without accents, digits, '-' and '_'")
    if wrong := vocabulary.misspelt(classes, kvs):
        raise AssemblyError(f"{ident}: {wrong}" if ident else wrong)


def check_citations(node: dict) -> None:
    """Refuse a reference and a cross-reference in the same brackets: "[1, Theorem 2]" says
    nothing. Pandoc also reads "@thm:x [@book]" as one citation, whose first item is in the
    text: that one is fine, "Theorem 2 [1]"."""
    if node.get("t") != "Cite":
        return
    items = node["c"][0]
    if (items[0]["citationMode"]["t"] == "AuthorInText" and ":" in items[0]["citationId"]):
        items = items[1:]
    if len({":" in i["citationId"] for i in items}) > 1:
        raise AssemblyError(
            "a reference and a cross-reference in the same brackets: "
            + "; ".join("@" + i["citationId"] for i in node["c"][0])
            + ". Write the cross-reference outside them: @thm:x [@book]")


def check_dollars(blocks: list, text: str) -> None:
    """Refuse a dollar sign read as text: a formula without its end, or with a space inside its
    signs. The one the author wants in the text is written \\$."""
    if _with_dollar(blocks) and (found := _with_dollar(
            json.loads(_pandoc_json(text.replace("\\$", "")))["blocks"])):
        start = stringify(found["c"])
        start = start[:60].rstrip() + "…" if len(start) > 60 else start
        raise AssemblyError(f"a '$' is read as text in the paragraph \u201c{start}\u201d: a formula "
                            "is not closed, or has a space just inside its $ (a dollar sign is "
                            "written \\$)")


def _with_dollar(blocks: list) -> dict | None:
    """The first paragraph with a dollar sign in its text."""
    found: list[dict] = []

    def visit(n):
        if n.get("t") in ("Para", "Plain"):
            walk(n["c"], lambda x: found.append(n)
                 if x.get("t") == "Str" and "$" in x["c"] else None)
    walk(blocks, visit)
    return found[0] if found else None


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


QUOTES = {"DoubleQuote": "“”", "SingleQuote": "‘’"}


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
        elif t in ("Span", "Link", "Cite"):
            out.append(stringify(i["c"][-1]))
        elif t == "Quoted":  # the pandoc of Quarto 1.11 reads “x” as a plain string, not "x"
            left, right = QUOTES[i["c"][0]["t"]]
            out.append(left + stringify(i["c"][1]) + right)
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


def page_of(label: str, kind: str = "") -> str:
    """Where the site shows a file: its page, or the PDF of the supplement."""
    if kind == SUPPLEMENT:
        return f"{SUPPLEMENT_PDF}.pdf"
    return label.replace(":", "-") + ".html"


# ---------------------------------------------------------------- the tree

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
    with in_file(original):
        a = skeleton(read_ast(root / "content" / original))
    with in_file(translation):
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
    from . import edition as editions
    from . import exams, models
    from .lang import NAMES
    from .numbering import Numbering
    from .reading import FileReader
    if division not in ("section", "chapter"):
        raise AssemblyError(f"content/metadata.toml: division '{division}' is not "
                            "'section' or 'chapter'")
    files = editions.files_of(root, structure, edition)
    if translation:
        editions.translate(root, files, translation)
    asts = {f["file"]: read_ast(root / "content" / f["file"]) for f in files}
    published = editions.published_solutions(files, asts)
    numbering = Numbering(names or NAMES["en"], division)
    tree = Tree([], numbering.entries, files, {})
    for f in files:
        FileReader(root, f, tree, numbering, published,
                   lambda: editions.exercises_of_drafts(root, structure, asts)
                   ).read(asts[f["file"]])
    models.check(tree.bricks)
    exams.check_paper(tree)
    return tree
