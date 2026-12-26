"""Lean: link the statements to their declarations, and check their status.

A statement declares its declarations once, `lean="AdjointMethod.hasFDerivAt_reduced"`. The
status of every declaration of the library is computed by `./build lean`
(tools/lean_library.py runs `lake build`, then tools/lean/query.lean) and written to out/internal/lean/status.json:

    {"toolchain": "leanprover/lean4:v4.35.0", "mathlib": "v4.35.0",
     "declarations": {"<name>": {"kind", "module", "file", "first", "last", "axioms", "code",
                                  "statement", "proof"}}}

A theorem has its statement and its proof apart (the code is both); a definition has its code only.

The assembler never runs Lean. It stops when a linked declaration does not exist, or when a
declaration of the library depends on an axiom that is not admitted (`sorryAx`: a `sorry`).
"""

from __future__ import annotations

import json
from pathlib import Path

from . import contribute
from .models import models_of, role
from .resources import markdown_text, table_cell
from .tree import STATEMENTS, Brick, Tree, Warning_

# The axioms of Lean's standard foundations: every other axiom is an error.
ADMITTED = ["propext", "Classical.choice", "Quot.sound"]


def load_status(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None


def check_library(status: dict) -> list[str]:
    """Every declaration of the library, linked or not, uses only the admitted axioms."""
    errors = []
    for name, d in sorted(status["declarations"].items()):
        if d["kind"] == "axiom":  # it depends on itself: said once
            errors.append(f"Lean: {name} ({d['file']}:{d['first']}) is an axiom: what is not "
                          "proved is a hypothesis of the theorem")
            continue
        bad = [a for a in d["axioms"] if a not in ADMITTED]
        if "sorryAx" in bad:
            errors.append(f"Lean: {name} ({d['file']}:{d['first']}) uses sorry")
            bad.remove("sorryAx")
        if bad:
            errors.append(f"Lean: {name} ({d['file']}:{d['first']}) depends on the axioms "
                          f"{', '.join(bad)}, which are not admitted")
    return errors


def link(bricks: list[Brick], status: dict | None) -> tuple[dict[str, dict], list[str]]:
    """{label: what the rendering needs} for the linked statements, and the errors."""
    linked = [b for b in bricks if b.lean]
    if not linked:
        return {}, []
    if status is None:
        return {}, ["Lean: statements are linked to Lean, but there is no status "
                    "(out/internal/lean/status.json): run ./build lean"]
    out, errors = {}, []
    decls = status["declarations"]
    for b in linked:
        missing = [n for n in b.lean if n not in decls]
        for n in missing:
            errors.append(f"{b.label}: the Lean declaration {n} does not exist")
        if missing:
            continue
        out[b.label] = {"declarations": [dict(decls[n], name=n) for n in b.lean],
                        "note": b.lean_note}
    return out, errors


def unlinked_modules(bricks: list[Brick], status: dict | None) -> list[str]:
    """Modules of the library that no statement links to (warnings, dev edition)."""
    if status is None:
        return []
    used = {status["declarations"][n]["module"] for b in bricks for n in b.lean
            if n in status["declarations"]}
    modules = sorted({d["module"] for d in status["declarations"].values()})
    return [Warning_(f"Lean: no statement links to the module {m}") for m in modules
            if m not in used]


def page_markdown(tree: Tree, links: dict[str, dict], status: dict | None, strings: dict,
                  shown: dict | None = None, repository: str = "",
                  language: str = "en", original: str | None = None) -> str:
    """The page "Formalisation" of the site: per chapter, the statements linked to Lean and the
    models (models.py), their declarations and their state; then, per hypothesis named, the
    counter-models. Empty (no page) without any; `shown` is what the site shows. With a public
    repository, it says how to compile the proofs again and how to contribute (contribute.py)."""
    bricks = [b for b in tree.bricks if not (shown and shown[b.label].omit)]
    if not (links or any(b.of for b in bricks)):
        return ""
    out = [strings["lean-page-intro"].format(
        lean=status["toolchain"].split(":")[-1], mathlib=status["mathlib"],
        axioms=", ".join(f"`{a}`" for a in ADMITTED)), ""] if links else []
    if links:
        out += [contribute.words(language)["caveat"], ""]
        if repository:
            out += [contribute.reproduce_link(repository, language, original or language), ""]
    for f in tree.files:
        # what can be linked: the statements and the definitions, not the other bricks
        statements = [b for b in bricks if b.file == f["file"] and b.kind in STATEMENTS]
        rows = []
        for b in statements:
            examples = models_of(bricks, b.label)
            if b.label in links or examples:
                rows.append(_row(b, f"[@{b.label}]", links, strings))
            rows += [_row(x, strings["lean-page-of"].format(
                role=markdown_text(role(x, b, strings)), statement=f"[@{b.label}]"), links, strings)
                for x in examples]
        if not rows:
            continue
        name = " ".join(x for x in (f.get("number", ""), f.get("title", "")) if x)
        out += [f"## {markdown_text(name)}", "", strings["lean-page-count"].format(
            n=sum(b.label in links for b in statements), total=len(statements)), "",
            *_table([strings[f"lean-page-{c}"] for c in ("statement", "lean", "state")], rows)]
        rows = [_hypothesis(b, h, bricks) for b in statements for h in b.hypotheses]
        if rows:
            out += [strings["lean-page-hypotheses"], "",
                    *_table([strings[f"lean-page-{c}"]
                             for c in ("statement", "hypothesis", "counter-model")], rows)]
    return "\n".join([*out, contribute.message(repository, language)])


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    return ["::: {.ocots-formalisation}",
            *(f"| {' | '.join(row)} |" for row in (head, [":---"] * len(head), *rows)), ":::", ""]


def _name(b: Brick) -> str:
    """The title of an example, a link to it: in the text or in the block of its statement."""
    return f"[{table_cell(b.title or b.label)}]({b.page}#{b.label})"


def _row(b: Brick, what: str, links: dict[str, dict], strings: dict) -> list[str]:
    title = f" ({_name(b) if b.of else table_cell(b.title)})" if b.of or b.title else ""
    if b.label not in links:
        return [what + title, "", strings["lean-page-none"]]
    code = ", ".join(f"`{d['name']}`" for d in links[b.label]["declarations"])
    return [what + title, code, strings["lean-page-note" if links[b.label]["note"]
                                        else "lean-page-same"]]


def _hypothesis(b: Brick, name: str, bricks: list[Brick]) -> list[str]:
    found = [_name(x) for x in bricks if x.of == b.label and x.drops == name]
    return [f"[@{b.label}]", table_cell(b.hypotheses[name]), ", ".join(found)]


def summary(status: dict | None) -> dict:
    """What the appendix and the drawers print about the setting."""
    if status is None:
        return {}
    return {"toolchain": status["toolchain"], "mathlib": status["mathlib"],
            "axioms": ADMITTED}
