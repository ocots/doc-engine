"""Lean: link the statements to their declarations, and check their status.

A statement declares its declarations once, `lean="AdjointMethod.hasFDerivAt_reduced"`. The
status of every declaration of the library is computed by `./build lean` (tools/build.py runs
`lake build`, then tools/lean/query.lean) and written to out/internal/lean/status.json:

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

from .tree import Brick, Warning_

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


def summary(status: dict | None) -> dict:
    """What the appendix and the drawers print about the setting."""
    if status is None:
        return {}
    return {"toolchain": status["toolchain"], "mathlib": status["mathlib"],
            "axioms": ADMITTED}
