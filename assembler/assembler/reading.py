"""The reading of a file: its headers, its bricks and what it cites, checked and numbered.

A file is read once, block by block, in the order of the text. What the blocks of a file may
hold, and where, is checked here; the numbers are given by numbering.py.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from . import exams, models, proglang, quiz
from .figures import figure_files
from .numbering import Numbering
from .tree import (
    ACTIVITY,
    ANSWER,
    DOCUMENTS,
    IGNORE_RE,
    INCLUDE,
    LEAN_NAME_RE,
    LEAN_NOTE,
    STATEMENTS,
    SUPPLEMENT,
    AssemblyError,
    Brick,
    Tree,
    activities_in,
    answers_in,
    attr,
    brick_kind,
    cited_labels,
    equation_labels,
    in_file,
    page_of,
    solution_refs,
    split_brick,
    stray_fences,
    stringify,
    without_answers,
)


class FileReader:
    """Read one file `f` of the edition into `tree`, with the numbers of `numbering`.

    `published`: the exercises whose solutions a tutorial publishes; `drafts`: gives the
    exercises of the chapters left out of the edition, read only for an error.
    """

    def __init__(self, root: Path, f: dict, tree: Tree, numbering: Numbering,
                 published: set[str], drafts: Callable[[], set[str]]):
        self.root, self.f, self.tree, self.numbering = root, f, tree, numbering
        self.published, self.drafts = published, drafts
        self.file: str = f["file"]
        self.is_document = f["kind"] in DOCUMENTS
        self.section_label: str | None = None
        self.loose: set[str] = set()
        self.flow: list[tuple[str, str]] = []

    def read(self, blocks: list) -> None:
        f = self.f
        if stray_fences(blocks):
            raise AssemblyError(f"{self.file}: a line ':::' is read as text: a fenced div "
                                "must be preceded by a blank line, and written "
                                '::: {#label .class key="value"}')
        self._set_page()
        self.tree.flow[self.file] = self.flow
        if f["kind"] == "td":
            f["exercises"] = {}
        if f["kind"] == "exam":
            with in_file(self.file):
                f.update(exams.read(self.file, blocks))
        else:
            exams.refuse_points(self.file, blocks)
        if self.is_document:
            with self.numbering.apart():
                self._read_blocks(blocks)
        elif f["kind"] == SUPPLEMENT:
            with self.numbering.supplement():
                self._read_blocks(blocks)
        else:
            self._read_blocks(blocks)
        self.tree.loose_refs[self.file] = self.loose
        if self.is_document and "title" not in f:
            raise AssemblyError(f"{self.file}: a tutorial starts with its title "
                                f"# ... {{#{f['label']}}}")

    def _set_page(self) -> None:
        f = self.f
        if f["kind"] != "tp":
            f["page"] = page_of(f["label"], f["kind"])
            return
        languages = f["programming-languages"]
        stem = f["label"].replace(":", "-")
        f["programming-pages"] = {x: f"{stem}-{x}.html" for x in languages}
        proglang.validate_source((self.root / "content" / self.file).read_text(),
                                 languages, self.file)
        f["page"] = f["programming-pages"][languages[0]]

    def _read_blocks(self, blocks: list) -> None:
        for b in blocks:
            self._note_flow(b)
            if b["t"] == "Header":
                if self.is_document:
                    self._document_header(b)
                else:
                    self._header(b)
                continue
            self._place_activities(b)
            kind, label = brick_kind(b)
            if quiz.quizzes_in(b):
                self._quiz(b, kind)
            elif kind is None and b["t"] == "Div" and INCLUDE in attr(b)[2]:
                self._include(b)
            else:
                self._refuse_misplaced(b, kind, label)
                if kind is None:
                    self._text(b)
                else:
                    with in_file(self.file):
                        self._brick(b, kind, label)

    def _note_flow(self, b: dict) -> None:
        """The sequence of the blocks, for the conventions; the bricks add themselves."""
        ignore = IGNORE_RE.search(b["c"][1]) if b["t"] == "RawBlock" else None
        if b["t"] == "Header":
            self.flow.append(("header", attr(b)[0]))
        elif ignore:
            self.flow.append(("ignore", f"{ignore.group(1)} {ignore.group(2)}".strip()))
        elif (brick_kind(b)[0] is None and b["t"] != "RawBlock"
              and not activities_in(b)):  # an activity is on the site only: no text
            self.flow.append(("text", ""))

    # ------------------------------------------------------------ headers

    def _document_header(self, b: dict) -> None:
        f, level, ident = self.f, b["c"][0], attr(b)[0]
        if level == 1:
            if ident != f["label"]:
                raise AssemblyError(f"{self.file}: the title must be {{#{f['label']}}}")
            self.numbering.document(f, ident)
            f["title"] = stringify(b["c"][2])
        elif level == 2:
            self.numbering.document_section(f, ident)

    def _header(self, b: dict) -> None:
        f, level, ident = self.f, b["c"][0], attr(b)[0]
        if level == 1 and f["kind"] == "part":
            self.numbering.part(f, ident)
            f["title"] = stringify(b["c"][2])
            if ident != f["label"]:
                raise AssemblyError(f"{self.file}: the part header must be {f['label']}")
        elif level == 1:
            if ident != f["label"]:
                raise AssemblyError(f"{self.file}: the title must be {{#{f['label']}}}, its id "
                                    "in content/structure.toml")
            f["title"] = stringify(b["c"][2])
            self.numbering.chapter(f, ident)
            self.section_label = ident
        elif level == 2:
            self.numbering.section(f, ident)
        elif level == 3 and f["kind"] != "part" and "unnumbered" not in attr(b)[1]:
            self.numbering.subsection(f, ident, stringify(b["c"][2]))

    # ------------------------------------------------------------ what is not a brick

    def _place_activities(self, b: dict) -> None:
        for name in activities_in(b):
            where = f"{self.file}: activity {name}"
            if b["t"] != "Div" or attr(b)[2].get(ACTIVITY) != name:
                raise AssemblyError(f"{where}: placed between the blocks of a chapter, not "
                                    "inside one")
            if self.f["kind"] == SUPPLEMENT:
                raise AssemblyError(f"{where}: placed in a chapter that has a page on the site, "
                                    "not in the supplement")
            if not b["c"][1]:
                raise AssemblyError(f"{where}: a sentence must bring it")
            if name in self.tree.activities:
                raise AssemblyError(f"{where}: placed twice")
            self.tree.activities[name] = self.file

    def _quiz(self, b: dict, kind: str | None) -> None:
        if kind or not quiz.is_quiz(b):
            raise AssemblyError(f"{self.file}: a quiz is placed between the blocks of a "
                                "chapter, not inside one")
        if self.is_document:
            raise AssemblyError(f"{self.file}: a quiz is in a chapter or its slides, not "
                                "in a tutorial, a practical work or an exam")
        about = quiz.check(self.file, b)
        self.loose |= cited_labels(b) | ({about} if about else set())
        self.numbering.equations(self.f, b)

    def _include(self, b: dict) -> None:
        """An exercise of the course that a tutorial includes."""
        f, target = self.f, attr(b)[2][INCLUDE]
        if f["kind"] != "td":
            raise AssemblyError(f"{self.file}: only a tutorial includes an exercise ({target})")
        if b["c"][1]:
            raise AssemblyError(f"{self.file}: the inclusion of {target} is empty: the "
                                "exercise is written in its chapter")
        e = self.tree.entries.get(target)
        if e is None or e.kind != "exercise":
            raise AssemblyError(
                f"{self.file}: {target} is not an exercise of the course"
                + (" in this edition (its chapter is a draft)" if target in self.drafts()
                   else ""))
        if e.page == page_of("", SUPPLEMENT):
            raise AssemblyError(f"{self.file}: {target} is in the supplement: a tutorial "
                                "includes the exercises of the course")
        if target in f["exercises"]:
            raise AssemblyError(f"{self.file}: {target} is included twice")
        f["exercises"][target] = len(f["exercises"]) + 1
        self.flow.append(("brick", target))

    def _refuse_misplaced(self, b: dict, kind: str | None, label: str | None) -> None:
        if self.f["kind"] == "td" and kind in ("exercise", "solution"):
            target = label.split(":", 1)[1] if kind == "solution" else label
            raise AssemblyError(
                f"{self.file}: {label}: an exercise of a tutorial is also in the course. "
                f"Write it, with its solution, in a chapter, and include it here: "
                f'::: {{{INCLUDE}="{target}"}}')
        if kind == "solution":
            raise AssemblyError(
                f"{self.file}: {label}: a solution is written in its exercise, as "
                f"::: {ANSWER} divs after the questions they answer")
        if kind is None and answers_in(b):
            raise AssemblyError(f"{self.file}: an ::: {ANSWER} div outside an exercise")
        if kind not in (None, "exercise") and answers_in(b):
            raise AssemblyError(f"{label}: only an exercise has ::: {ANSWER} divs")

    def _text(self, b: dict) -> None:
        self.loose |= cited_labels(b)
        self.numbering.equations(self.f, b)
        if b["t"] == "Div" and any(brick_kind(x)[0] for x in b["c"][1]):
            raise AssemblyError(f"{self.file}: a brick inside a plain div")

    # ------------------------------------------------------------ bricks

    def _brick(self, b: dict, kind: str, label: str) -> None:
        f = self.f
        model = models.attachment(b, kind, label)
        collected = model.get("place") == "collection"
        hyps = models.hypotheses(b, label)
        if hyps and kind not in STATEMENTS:
            raise AssemblyError(f"{label}: only a statement names its hypotheses (.hyp)")
        if collected and equation_labels(b):
            raise AssemblyError(f"{label}: an example of the collection takes no number, nor "
                                "do its equations: no \\label in it")
        if not collected:  # the collection is not in the text
            self.flow.append(("brick", label))
        title, variants = split_brick(b, label)
        if any(brick_kind(x)[0] for blocks in variants.values() for x in blocks):
            raise AssemblyError(f"{label}: a brick cannot contain another brick")
        answers = _answers(b, label, variants) if kind == "exercise" else []
        refs = {v: cited_labels(without_answers(blocks)) | cited_labels(title)
                for v, blocks in variants.items()}
        figure = None
        if kind == "figure":
            if list(variants) != ["full"]:
                raise AssemblyError(f"{label}: the variants of a figure are its "
                                    "renderings; its caption has no variants")
            figure = figure_files(self.root, label)
            renderings = ["static"] + (["interactive"] if "ojs" in figure else [])
            refs = {v: refs["full"] for v in renderings}
            variants = dict.fromkeys(renderings)
        lean_note = LEAN_NOTE in variants
        lean = _lean_names(b, label, lean_note, kind in STATEMENTS or bool(model))
        variants.pop(LEAN_NOTE, None)
        brick = Brick(label, kind, self.file, f["page"], self.section_label, list(variants),
                      title=stringify(title), refs=refs,
                      target=label.split(":", 1)[1] if kind == "proof" else None,
                      figure=figure, lean=lean, lean_note=lean_note, of=model.get("of"),
                      drops=model.get("drops"), place=model.get("place"), hypotheses=hyps)
        self.tree.bricks.append(brick)
        # its answers: the brick of its solution, when this edition has it
        if answers and (f["with_solutions"] or label in self.published):
            self._solution(label, answers)
        if brick.numbered:
            self.numbering.brick(f, label, kind)
        elif kind == "prose":
            self.numbering.add(f, label, "prose")
        self.numbering.equations(f, b)

    def _solution(self, label: str, answers: list) -> None:
        solution = f"solution:{label}"
        self.flow.append(("brick", solution))
        refs = solution_refs(answers, label)
        self.tree.bricks.append(Brick(solution, "solution", self.file, self.f["page"],
                                      self.section_label, list(refs), refs=refs, target=label))


def _answers(b: dict, label: str, variants: dict[str, list]) -> list:
    answers = answers_in(b)
    if answers and list(variants) != ["full"]:
        raise AssemblyError(f"{label}: an exercise with answers has no variants; "
                            "the short version of a solution is written in each answer")
    if any(answers_in(a["c"][1]) for a in answers):
        raise AssemblyError(f"{label}: an answer inside an answer")
    return answers


def _lean_names(b: dict, label: str, note: bool, allowed: bool) -> list[str]:
    """The Lean declarations a brick is linked to; `note`: it has a lean-note child div."""
    lean = attr(b)[2].get("lean", "").split()
    if (lean or note) and not allowed:
        raise AssemblyError(f"{label}: only a statement, or a model of one (of=...), can "
                            "be linked to Lean")
    if note and not lean:
        raise AssemblyError(f"{label}: a {LEAN_NOTE} without lean declarations")
    for name in lean:
        if not LEAN_NAME_RE.match(name):
            raise AssemblyError(f"{label}: '{name}' is not a Lean name")
    if len(set(lean)) != len(lean):
        raise AssemblyError(f"{label}: a Lean declaration is given twice")
    return lean
