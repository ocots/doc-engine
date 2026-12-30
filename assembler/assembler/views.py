"""Views: what each view does with each brick, and the checks on these choices.

A view file (views/<name>.toml) has:

    [view]
    format = "latex" | "html" | "revealjs"
    omit-numbered = false          # may the view omit a numbered object?
    lean = "none"                  # what the PDF shows of the statements formalised in Lean:
                                   # "none", "mark" (a mark in their title) or "appendix"
                                   # (the mark, and an appendix with the declarations).
                                   # latex only: the site shows them always. The links and
                                   # the proofs are checked whatever the choice.

    [defaults.<category>]          # prose, statement, remark, example, proof, figure,
                                   # exercise, solution
    variant = "full"               # the variant shown ("none": nothing in the flow)...
    variants = ["short", "full"]   # ...or several, as tabs (html, revealjs)
    missing = "omit"               # when the brick has none of them: omitted (default
                                   # "first": its first variant); defaults only
    fold = true                    # folded (html, revealjs)
    appendix = "full"              # a proof also given in the appendix (latex only)
    omit = true                    # not shown

    [blocks."<label>"]             # the same keys, for one brick; proofs: "proof:<label>"

A default asks for variants a brick may not have: it keeps those the brick has,
or falls back on its first variant (or omits the brick, with missing = "omit"). A choice
for one brick is strict.

The slides (format revealjs) may omit numbered objects (omit-numbered = true), and their
references to omitted bricks lead to the site: they raise no warning.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .tree import AssemblyError, Brick, Tree, Warning_

KEYS = {"variant", "variants", "fold", "appendix", "omit", "missing"}
FORMATS = ("latex", "html", "revealjs", "ipynb")
LEAN = ("none", "mark", "appendix")
CATEGORIES = {"prose", "statement", "remark", "example", "proof", "figure", "exercise",
              "solution"}


@dataclass
class Decision:
    variants: list[str] = field(default_factory=list)  # shown, in order; empty if omitted
    fold: bool = False
    appendix: str | None = None
    omit: bool = False

    def summary(self) -> str:
        if self.omit:
            return "omitted"
        parts = []
        if not self.variants:
            parts.append("appendix only")
        elif len(self.variants) == 1:
            parts.append(self.variants[0])
        else:
            parts.append("tabs: " + ", ".join(self.variants))
        if self.appendix:
            parts.append(f"{self.appendix} in appendix")
        if self.fold:
            parts.append("folded")
        return " · ".join(parts)

    def as_json(self) -> dict:
        out = {"variants": self.variants, "fold": self.fold, "omit": self.omit}
        if self.appendix:  # no null in the JSON: it would be true in Lua
            out["appendix"] = self.appendix
        return out


@dataclass
class View:
    name: str
    format: str
    omit_numbered: bool
    defaults: dict[str, dict]
    blocks: dict[str, dict]
    lean: str = "none"


def load_view(path: Path) -> View:
    data = tomllib.loads(path.read_text())
    meta = data.get("view", {})
    fmt = meta.get("format")
    if fmt not in FORMATS:
        raise AssemblyError(f"{path.name}: [view] format must be one of {', '.join(FORMATS)}")
    lean = meta.get("lean", "none")
    if lean not in LEAN:
        raise AssemblyError(f"{path.name}: [view] lean must be one of {', '.join(LEAN)}")
    if "lean" in meta and fmt != "latex":
        raise AssemblyError(f"{path.name}: [view] lean is for a latex view")
    defaults = data.get("defaults", {})
    for cat, spec in defaults.items():
        if cat not in CATEGORIES:
            raise AssemblyError(f"{path.name}: unknown category [defaults.{cat}]")
        _check_keys(path.name, f"defaults.{cat}", spec)
    blocks = data.get("blocks", {})
    for label, spec in blocks.items():
        _check_keys(path.name, f'blocks."{label}"', spec)
        if "missing" in spec:
            raise AssemblyError(f'{path.name}: [blocks."{label}"] missing is for defaults only')
    return View(path.stem, fmt, meta.get("omit-numbered", False), defaults, blocks, lean)


def _check_keys(file: str, where: str, spec: dict):
    unknown = set(spec) - KEYS
    if unknown:
        raise AssemblyError(f"{file}: [{where}] unknown keys: {', '.join(sorted(unknown))}")
    if spec.get("missing", "first") not in ("first", "omit"):
        raise AssemblyError(f"{file}: [{where}] missing must be first or omit")
    if "variant" in spec and "variants" in spec:
        raise AssemblyError(f"{file}: [{where}] give variant or variants, not both")


def decide(view: View, brick: Brick, errors: list[str]) -> Decision:
    default = view.defaults.get(brick.category, {})
    explicit = view.blocks.get(brick.label, {})
    if brick.place == "collection" and view.format != "html":
        if explicit:
            errors.append(f"{view.name}: {brick.label} is in the collection, on the site only")
        return Decision(omit=True)
    spec = default | explicit
    where = f"{view.name}: {brick.label}"
    d = Decision(fold=spec.get("fold", False), omit=spec.get("omit", False))

    if spec.get("variant") == "none":          # nothing in the flow (appendix only)
        wanted = []
    else:
        wanted = spec.get("variants") or [spec.get("variant", "full")]
    if not wanted:
        d.variants = []
    elif "variant" in explicit or "variants" in explicit:
        missing = [v for v in wanted if v not in brick.variants]
        if missing:
            errors.append(f"{where}: no variant {', '.join(missing)} "
                          f"(has {', '.join(brick.variants)})")
        d.variants = [v for v in wanted if v in brick.variants]
    else:
        d.variants = [v for v in wanted if v in brick.variants]
        if not d.variants:
            if spec.get("missing") == "omit":
                d.omit = True
            else:
                d.variants = brick.variants[:1]

    appendix = spec.get("appendix")
    if appendix:
        if brick.kind != "proof":
            errors.append(f"{where}: only a proof can go to the appendix")
        elif appendix not in brick.variants:
            if "appendix" in explicit:
                errors.append(f"{where}: no variant {appendix} for the appendix")
        else:
            d.appendix = appendix
    if spec.get("variant") == "none" and not d.appendix and not d.omit:
        errors.append(f"{where}: variant none needs an appendix")

    if view.format == "latex":
        if len(d.variants) > 1:
            errors.append(f"{where}: a PDF cannot show several variants (tabs)")
        d.fold = False
    if view.format != "latex" and d.appendix:
        errors.append(f"{where}: no appendix in an {view.format} view")
        d.appendix = None
    if d.appendix and d.appendix in d.variants and len(d.variants) == 1:
        d.appendix = None  # the same text twice: keep it in the flow only
    if d.omit:
        d.variants, d.appendix = [], None
        if brick.numbered and not view.omit_numbered:
            errors.append(f"{where}: this view cannot omit a numbered object")
    return d


def decide_all(view: View, tree: Tree) -> tuple[dict[str, Decision], list[str], list[str]]:
    """Decisions of a view for every brick, with errors and warnings."""
    errors: list[str] = []
    warnings: list[str] = []
    labels = {b.label for b in tree.bricks}
    for label in view.blocks:
        if label not in labels:
            errors.append(f"{view.name}: [blocks.\"{label}\"] is not a brick")
    decisions = {b.label: decide(view, b, errors) for b in tree.bricks}

    # the slides link to the site for what they omit
    hidden = {lab for lab, d in decisions.items() if d.omit} if view.format != "revealjs" else set()
    for b in tree.bricks:
        d = decisions[b.label]
        shown = set(d.variants) | ({d.appendix} if d.appendix else set())
        for v in shown:
            for ref in sorted(b.refs[v] & hidden):
                warnings.append(Warning_(f"{view.name}: {b.label} ({v}) refers to {ref}, "
                                         f"omitted in this view", b.page,
                                         file=f"content/{b.file}", label=b.label))
    page_of_file = {f["file"]: f.get("page") for f in tree.files}
    for file, refs in tree.loose_refs.items():
        for ref in sorted(refs & hidden):
            warnings.append(Warning_(f"{view.name}: {file} refers to {ref}, omitted in this view",
                                     page_of_file.get(file), file=f"content/{file}"))
    return decisions, errors, warnings


def check_references(tree: Tree) -> list[str]:
    """References to labels that do not exist, and proofs of nothing."""
    errors = []
    known = set(tree.entries)
    collection = {b.label for b in tree.bricks if b.place == "collection"}

    def at(b: Brick, text: str) -> str:
        return Warning_(text, b.page, file=f"content/{b.file}", label=b.label)

    def unknown(where: str, ref: str) -> str:
        return (f"{where}: {ref} is in the collection: it has no number to refer to "
                '(place="prose" gives it one)' if ref in collection
                else f"{where}: unknown reference {ref}")
    for b in tree.bricks:
        for v, refs in b.refs.items():
            for ref in sorted(refs - known):
                errors.append(at(b, unknown(f"{b.file}: {b.label} ({v})", ref)))
        if b.kind == "proof" and b.target not in known:
            errors.append(at(b, f"{b.file}: {b.label}: proof of an unknown statement"))
        if b.kind == "solution" and not (b.target in known and b.target.startswith("exo:")):
            errors.append(at(b, f"{b.file}: {b.label}: solution of an unknown exercise"))
    for file, refs in tree.loose_refs.items():
        for ref in sorted(refs - known):
            errors.append(Warning_(unknown(file, ref), file=f"content/{file}"))
    return errors
