"""The slides of a chapter written on their own: their text, and the bricks they include.

A chapter may have a slides file (structure.toml: slides = "1-suites/suites.slides.qmd").
The slides then tell their own story (conventions, SL12): their text is not the poly's,
and they show only the bricks they include. Without one, the slides of the chapter are
made from the chapter itself: one slide per brick the view slides shows.

    # Title of the chapter {#chap:...}   the title slide of the chapter
    ::: opening                         a slide without title: what the chapter brings,
                                        in a sentence and a formula; then the outline
    ## Section                          a section, as the slides tell it (not the poly's)
    ### What to retain                  a slide, titled by what it says (SL13);
    ### Further {.bonus}                beyond what is expected, marked as such (SL16)
    ::: {include="thm:..." proof="short"}   a brick of the course, with its number; for a
                                        statement, its proof: a variant of the proof, or
                                        "poly" (a link to it); none by default
    ::: {include="fig:..." height="45%"}    a figure, at this part of the height of the slide,
                                        on the web and in the PDF, never wider than the text
    ::: {simplifies="thm:..."}          a simpler statement, written here, said to be a
                                        special case of the statement of the course (SL1)
    ::: idea                            the idea of a proof (SL5)
    ::: invite                          a time to work: the prompt, then what to do; its
                                        answer (::: answer, and the proofs it includes)
                                        comes after a pause (SL10)
    ::: flash                           a quick question, with its choices; its answer
                                        after a pause (SL15)
    ::: quiz                            the same, its choices written as in a chapter
                                        (quiz.py): the ticks do not show on the slide
    ::: skills                          the closing slide "What you should be able to do",
                                        each item citing its exercises (SL14)

The text uses the macros, the references (@thm:...) and the pauses (. . .) of the course.
A translation (suites.slides.en.qmd) includes the same bricks, in the same order.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import quiz
from .tree import (
    STATEMENTS,
    SUPPLEMENT,
    AssemblyError,
    Tree,
    attr,
    brick_kind,
    cited_labels,
    page_of,
    read_ast,
)
from .views import Decision

CLASSES = {"opening", "invite", "flash", "quiz", "skills", "idea"}
ANSWERED = {"invite", "flash", "quiz"}  # the blocks that may hold an ::: answer
HEIGHT = re.compile(r"(\d+)%")  # of a figure on a slide: a whole percentage
HEIGHTS = range(10, 91)  # the title and the caption need some room
POLY = "poly"  # the proof of an included statement: a link to the poly


def read_slides(root: Path, tree: Tree) -> tuple[dict[str, dict[str, str | None]], list[str]]:
    """The bricks each slides file includes (label -> proof choice), and the errors."""
    bricks = {b.label: b for b in tree.bricks}
    proofs = {b.target: b for b in tree.bricks if b.kind == "proof"}
    known = set(tree.entries)
    out: dict[str, dict[str, str | None]] = {}
    errors: list[str] = []
    for f in tree.files:
        if not f.get("slides"):
            continue
        name = f["slides"]
        blocks = read_ast(root / "content" / name)
        included: dict[str, str | None] = {}
        for b in blocks:
            if b["t"] == "Header" and b["c"][0] == 1 and attr(b)[0] != f["label"]:
                errors.append(f"{name}: the title must be {{#{f['label']}}}, the one of its "
                              "chapter")

        def visit(blocks: list, inside: set[str], name=name, included=included):
            for b in blocks:
                if b["t"] != "Div":
                    continue
                _, classes, kv = attr(b)
                kind, label = brick_kind(b)
                if kind is not None:
                    errors.append(f"{name}: {label}: a brick is written in its chapter; the "
                                  f'slides include it, ::: {{include="{label}"}}')
                    continue
                if "include" in kv:
                    target, proof = kv["include"], kv.get("proof")
                    b_ = bricks.get(target)
                    if b_ is None or b_.kind in ("proof", "solution"):
                        errors.append(f"{name}: {target} is not a brick of this edition "
                                      "(a proof comes with its statement: proof=...)")
                    elif b_.page == page_of("", SUPPLEMENT):
                        errors.append(f"{name}: {target} is in the supplement: the slides "
                                      "include what is in the course")
                    elif b_.place == "collection":
                        errors.append(f"{name}: {target} is in the collection, on the site only "
                                      '(place="prose" puts it in the text)')
                    elif target in included:
                        errors.append(f"{name}: {target} is included twice")
                    elif b["c"][1]:
                        errors.append(f"{name}: the inclusion of {target} is empty: the "
                                      "brick is written in its chapter")
                    elif proof is not None:
                        p = proofs.get(target)
                        if p is None:
                            errors.append(f"{name}: {target} has no proof (proof={proof})")
                        elif proof != POLY and proof not in p.variants:
                            errors.append(f"{name}: {target}: no proof variant {proof} (has "
                                          f"{', '.join(p.variants)}, or {POLY})")
                    if "height" in kv:
                        errors.extend(_height_errors(name, target, kv["height"]))
                    if b_ is not None:
                        included[target] = proof
                    continue
                if "simplifies" in kv:
                    target = kv["simplifies"]
                    if target not in bricks or bricks[target].kind not in STATEMENTS:
                        errors.append(f"{name}: simplifies {target}: not a statement of the "
                                      "course")
                if "answer" in classes and not inside & ANSWERED:
                    errors.append(f"{name}: an ::: answer outside an invite or a flash "
                                  "question")
                if quiz.is_quiz(b):
                    try:
                        about = quiz.check(name, b)
                    except AssemblyError as e:
                        errors.append(str(e))
                    else:
                        if about and about not in known:
                            errors.append(f"{name}: unknown reference {about}")
                visit(b["c"][1], inside | (set(classes) & CLASSES))

        visit(blocks, set())
        for ref in sorted(cited_labels(blocks) - known):
            errors.append(f"{name}: unknown reference {ref}")
        out[name] = included
        f["slides-bricks"] = list(included)
    return out, errors


def _height_errors(name: str, target: str, height: str) -> list[str]:
    """What is wrong with the height that an inclusion gives, if anything."""
    if not target.startswith("fig:"):
        return [f"{name}: {target}: height is for a figure"]
    m = HEIGHT.fullmatch(height)
    if not m or int(m.group(1)) not in HEIGHTS:
        return [f"{name}: {target}: height={height!r}: a whole percentage of the height of the "
                f'slide is expected, from {HEIGHTS[0]}% to {HEIGHTS[-1]}%, as height="45%"']
    return []


def check_translation(root: Path, original: str, translation: str):
    """A translation of slides includes the same bricks, with the same proofs, in order."""
    def includes(name: str) -> list[tuple[str, str]]:
        found = []

        def visit(blocks):
            for b in blocks:
                if b["t"] == "Div":
                    kv = attr(b)[2]
                    if "include" in kv:
                        found.append((kv["include"], kv.get("proof", "")))
                    visit(b["c"][1])
        visit(read_ast(root / "content" / name))
        return found
    if includes(original) != includes(translation):
        raise AssemblyError(f"content/{translation} does not include the bricks of "
                            f"content/{original} in the same order, with the same proofs")


def decide(decisions: dict[str, Decision], tree: Tree,
           slides: dict[str, dict[str, str | None]]):
    """The decisions of the view slides for the chapters with slides of their own: what
    they include, as the view shows it (or its first variant, if the view omits it), the
    proofs they ask for; nothing else."""
    included: dict[str, str | None] = {}
    for inc in slides.values():
        included |= inc
    covered = {f["file"] for f in tree.files if f.get("slides")}
    for b in tree.bricks:
        if b.file not in covered and b.label not in included and b.target not in included:
            continue
        d = decisions[b.label]
        if b.kind == "proof":
            choice = included.get(b.target) if b.target in included else None
            if choice in (None, POLY):
                d.omit, d.variants = True, []
            else:
                d.omit, d.variants, d.fold = False, [choice], False
        elif b.label in included:
            if d.omit or not d.variants:
                d.omit, d.variants = False, b.variants[:1]
        else:
            d.omit, d.variants = True, []
