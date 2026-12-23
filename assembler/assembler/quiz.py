"""The questions of a chapter: `::: quiz`, its choices and its answer.

    ::: {.quiz about="def:convergence"}
    Does a bounded sequence always converge?

    - [ ] Yes

        Why one may think so, and what is wrong (optional, for any choice).

    - [x] No

    :::: answer
    No: $((-1)^n)$ is bounded and does not converge.
    ::::
    :::

A question is not a brick: it has no number and nothing refers to it. Its choices are the only
task list of the block, the right ones ticked; the blocks of a choice after the first one
explain it. `about` (optional) is the label of what to read again. The site lets the reader
answer, the PDF gives the answers after the solutions of the exercises, and the slides show it
as a quick question (slides.py). A translation has the same questions: the same `about`, the
same ticks in the same order.
"""

from __future__ import annotations

from .tree import AssemblyError, attr, is_answer, stringify, walk

QUIZ = "quiz"
TICKS = {"\u2610": False, "\u2612": True}  # how pandoc reads - [ ] and - [x]


def is_quiz(node) -> bool:
    return isinstance(node, dict) and node.get("t") == "Div" and QUIZ in attr(node)[1]


def quizzes_in(fragment) -> list[dict]:
    """The questions of a fragment, in order, at any depth."""
    found: list[dict] = []
    walk(fragment, lambda n: found.append(n) if is_quiz(n) else None)
    return found


def _tick(item: list) -> bool | None:
    """Is this item of a list ticked? None: it is not an item of a task list."""
    first = item[0]["c"][0] if item and item[0]["t"] in ("Plain", "Para") and item[0]["c"] else {}
    return TICKS.get(first.get("c")) if first.get("t") == "Str" else None


def ticks(quiz: dict) -> list[bool]:
    """The choices of a question, in order: True for a right one."""
    for b in quiz["c"][1]:
        if b["t"] == "BulletList":
            found = [_tick(item) for item in b["c"]]
            if None not in found:
                return found
    return []


def check(file: str, quiz: dict) -> str | None:
    """Check a question of `file`; the label it is about."""
    blocks = quiz["c"][1]
    text = next((stringify(b["c"]) for b in blocks if b["t"] in ("Para", "Plain")), "")
    where = f"{file}: quiz \u201c{text}\u201d"
    if not text:
        raise AssemblyError(f"{file}: a quiz starts with its question")
    choices = ticks(quiz)
    if len(choices) < 2:
        raise AssemblyError(f"{where}: its choices are a list, - [ ] or - [x] before each one, "
                            "two at least")
    if not any(choices):
        raise AssemblyError(f"{where}: no right choice (- [x])")
    if len([b for b in blocks if is_answer(b)]) != 1:
        raise AssemblyError(f"{where}: one ::: answer explains the answer")
    if len(quizzes_in(quiz)) > 1:
        raise AssemblyError(f"{where}: a quiz inside a quiz")
    return attr(quiz)[2].get("about")


def summary(quiz: dict) -> str:
    """What a translation keeps of a question."""
    about = attr(quiz)[2].get("about", "")
    return f"quiz {about} " + "".join("[x]" if c else "[ ]" for c in ticks(quiz))
