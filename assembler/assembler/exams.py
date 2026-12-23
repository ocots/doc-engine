"""An exam: its instructions, its points, and what its paper may cite (ocourses/demo-course.dev#197).

An exam is a document of its own, as a tutorial, but it writes its exercises: they are not in the
course, which would show them before the exam. It is declared in content/structure.toml:

    [[exam]]
    id = "exam:2026-2027-s1"
    year = "2026-2027"
    session = "1"
    file = "exams/2026-2027/session1.qmd"
    status = "draft"       # "published" once the exam is over
    solutions = "draft"    # "published" to publish its solutions too

Its file starts with its title, then its instructions, all three required; the text of the div is
an optional note (the parts are independent, ...):

    ::: {.instructions duration="1 h 30" documents="none" calculator="not allowed"}
    :::

An exercise has its points, a whole number, `::: {#exo:... points="8"}`, and each of its answers
those of its question, `:::: {.answer points="2.5"}`: they add up to those of the exercise. In an
exam, every exercise has points or none has; so have the answers of an exercise.

The paper is read without the course at hand: only its solutions may cite the course.
"""

from __future__ import annotations

import re
from fractions import Fraction

INSTRUCTIONS = "instructions"
FIELDS = ("duration", "documents", "calculator")
POINTS = "points"
YEAR = re.compile(r"^(\d{4})-(\d{4})$")
LABEL = re.compile(r"^exam:[A-Za-z0-9-]+$")
AMOUNT = re.compile(r"^\d+(\.\d+)?$")


def declared(t: dict) -> dict:
    """The fields of an exam in structure.toml, checked: its year, its session, its number."""
    from .tree import AssemblyError
    if not LABEL.match(t["id"]):
        raise AssemblyError(f"{t['file']}: the id of an exam is exam:<letters, digits, '-'>, "
                            f"not '{t['id']}'")
    for key in ("status", "solutions"):  # a misspelt setting must not decide what is published
        if t.get(key, "draft") not in ("published", "draft"):
            raise AssemblyError(f"{t['file']}: {key} '{t[key]}' is not 'published' or 'draft'")
    year, session = str(t.get("year", "")), str(t.get("session", ""))
    m = YEAR.match(year)
    if not m or int(m.group(2)) != int(m.group(1)) + 1:
        raise AssemblyError(f"{t['file']}: the year of an exam is an academic year, "
                            f"year = \"2026-2027\", not '{year}'")
    if not session:
        raise AssemblyError(f"{t['file']}: an exam has a session (session = \"1\")")
    return {"year": year, "session": session, "number": f"{year}, session {session}"}


def _points(attributes: dict, where: str) -> Fraction | None:
    from .tree import AssemblyError
    if POINTS not in attributes:
        return None
    text = attributes[POINTS]
    if not AMOUNT.match(text) or Fraction(text) == 0:
        raise AssemblyError(f"{where}: points=\"{text}\" is not a positive number (2, 0.5)")
    return Fraction(text)


def _show(x: Fraction) -> str:
    return f"{float(x):g}"


def points_in(block: dict) -> list[str]:
    """The points of an exercise and of its answers, in order: the same in every language."""
    from .tree import answers_in, attr
    return [f"{POINTS}={attr(b)[2][POINTS]}" for b in [block, *answers_in(block)]
            if POINTS in attr(b)[2]]


def read(file: str, blocks: list) -> dict:
    """The instructions of an exam and its total of points (0: none given), checked."""
    from .tree import AssemblyError, answers_in, attr, brick_kind
    found = [b for b in blocks if b["t"] == "Div" and INSTRUCTIONS in attr(b)[1]]
    if len(found) != 1:
        raise AssemblyError(f"{file}: an exam has one div .{INSTRUCTIONS}, with "
                            + ", ".join(f'{k}="..."' for k in FIELDS))
    given = attr(found[0])[2]
    missing = [k for k in FIELDS if not given.get(k, "").strip()]
    if missing:
        raise AssemblyError(f"{file}: the instructions do not give: {', '.join(missing)}")
    total, without = Fraction(0), []
    exercises = [b for b in blocks if brick_kind(b)[0] == "exercise"]
    for b in exercises:
        label = attr(b)[0]
        points = _points(attr(b)[2], label)
        marks = [_points(attr(a)[2], f"{label}, an answer") for a in answers_in(b)]
        if points is None:
            without.append(label)
            if any(m is not None for m in marks):
                raise AssemblyError(f"{label}: its answers have points, the exercise has none")
            continue
        if points.denominator != 1:  # LaTeX adds them up in a counter
            raise AssemblyError(f"{label}: the points of an exercise are a whole number, not "
                                f"{_show(points)}")
        total += points
        if any(m is not None for m in marks):
            if None in marks:
                raise AssemblyError(f"{label}: an answer has no points, the others have")
            if sum(marks) != points:
                raise AssemblyError(f"{label}: its answers add up to {_show(sum(marks))} points, "
                                    f"the exercise is worth {_show(points)}")
    if without and len(without) < len(exercises):
        raise AssemblyError(f"{file}: no points for {', '.join(without)}, the other exercises "
                            "have some")
    return {INSTRUCTIONS: {k: given[k] for k in FIELDS}, POINTS: int(total)}


def refuse_points(file: str, blocks: list) -> None:
    """Points outside an exam would be shown nowhere: an error rather than a silent loss."""
    from .tree import AssemblyError, attr, brick_kind
    for b in blocks:
        if brick_kind(b)[0] == "exercise" and points_in(b):
            raise AssemblyError(f"{file}: {attr(b)[0]}: only an exercise of an exam has points")


def check_paper(tree) -> None:
    """The paper of an exam cites only itself (conventions, EX1); its solutions may cite the
    course."""
    from .tree import AssemblyError
    for f in tree.files:
        if f["kind"] != "exam":
            continue
        cited = [("", tree.loose_refs[f["file"]])]
        cited += [(f"{b.label}: ", set().union(*b.refs.values())) for b in tree.bricks
                  if b.file == f["file"] and b.kind != "solution"]
        for where, labels in cited:
            for label in sorted(labels):
                e = tree.entries.get(label)
                if e is None or e.file != f["file"]:
                    raise AssemblyError(f"{f['file']}: {where}the paper of an exam does not cite "
                                        f"the course ({label}): name the result, or recall it; "
                                        "a solution may cite it")
