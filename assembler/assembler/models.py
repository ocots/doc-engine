"""Models and counter-models: the examples attached to a statement.

A statement names the hypotheses that a counter-model may drop, where it writes them:

    ::: {#thm:monotone}
    Toute suite [croissante]{.hyp name="croissante"} et [majorée]{.hyp name="majoree"} converge.
    :::

An example says of which statement it is a model (`of`), and which hypothesis it does not satisfy
when it is a counter-model (`drops`):

    ::: {#exa:entiers of="thm:monotone" drops="majoree" place="collection" lean="Suites.entiers"}

`place` is "prose" (default: an example of the text, with its number, also in the block "Explorer"
of its statement) or "collection": in this block and on the page "Formalisation" of the site only,
without a number, so that the site and the PDF keep the same ones.
"""

from __future__ import annotations

from .tree import STATEMENTS, AssemblyError, attr, stringify, walk

PLACES = ("prose", "collection")
KEYS = ("of", "drops", "place")


def hypotheses(block, where: str) -> dict[str, str]:
    """The hypotheses that a block names, [text]{.hyp name="..."}: name -> text."""
    found: dict[str, str] = {}

    def visit(n):
        if n.get("t") == "Span" and "hyp" in n["c"][0][1]:
            name, text = dict(n["c"][0][2]).get("name"), stringify(n["c"][1])
            if not name:
                raise AssemblyError(f'{where}: the hypothesis "{text}" has no name '
                                    '([text]{.hyp name="..."})')
            if name in found:
                raise AssemblyError(f"{where}: the hypothesis {name} is named twice")
            found[name] = text
    walk(block, visit)
    return found


def attachment(block, kind: str, label: str) -> dict[str, str]:
    """The attributes `of`, `drops` and `place` of an example (empty when it is of nothing)."""
    given = {k: v for k, v in attr(block)[2].items() if k in KEYS}
    if not given:
        return {}
    if kind != "example":
        raise AssemblyError(f"{label}: only an example has the attribute {next(iter(given))}")
    if "of" not in given:
        raise AssemblyError(f'{label}: {next(iter(given))} without of="...", the statement of '
                            "which it is a model")
    place = given.setdefault("place", PLACES[0])
    if place not in PLACES:
        raise AssemblyError(f"{label}: place '{place}' is not {' or '.join(PLACES)}")
    return given


def check(bricks: list) -> None:
    """`of` is a statement of the same file, `drops` one of its hypotheses."""
    by_label = {b.label: b for b in bricks}
    for b in bricks:
        if not b.of:
            continue
        target = by_label.get(b.of)
        if target is None or target.kind not in STATEMENTS:
            raise AssemblyError(f"{b.file}: {b.label}: of: {b.of} is not a statement of this edition")
        if target.file != b.file:
            raise AssemblyError(f"{b.file}: {b.label}: a model is in the file of its statement: {b.of} is "
                                f"in {target.file}")
        if b.drops and b.drops not in target.hypotheses:
            names = ", ".join(target.hypotheses) or "none"
            raise AssemblyError(f"{b.file}: {b.label}: drops: {b.of} has no hypothesis {b.drops} "
                                f"(named: {names})")


def models_of(bricks: list, label: str) -> list:
    """The models of a statement then its counter-models, in the order of its hypotheses."""
    mine = [b for b in bricks if b.of == label]
    order = next((list(b.hypotheses) for b in bricks if b.label == label), [])
    return ([b for b in mine if not b.drops]
            + sorted((b for b in mine if b.drops), key=lambda b: order.index(b.drops)))


def role(brick, target, strings: dict) -> str:
    """What an example is for its statement: "Model", "Counter-model, without “bounded”"."""
    if not brick.drops:
        return strings["model"]
    return strings["counter-model"].format(hypothesis=target.hypotheses[brick.drops])
