"""The files of an edition: which files of structure.toml it holds, in which order.

The students' edition ("public") holds the published files only, the teachers' one ("dev")
all of them. The chapters come first, then those of the supplement, then the documents of
their own (tutorials, practical works, exams). A file is a dict: its path, its label, its kind, its status; the reading
(reading.py) adds its page, its title and its number.
"""

from __future__ import annotations

from pathlib import Path

from . import exams, proglang
from .figures import figure_files
from .tree import (
    DOCUMENTS,
    INCLUDE,
    SUPPLEMENT,
    AssemblyError,
    attr,
    brick_kind,
    check_translation,
    read_ast,
    translated,
)
from .vocabulary import hint

# What structure.toml may say of a file: for all of them, then for one kind.
KEYS = {"id", "file", "status", "short", "solutions", "picture"}
KEYS_OF = {
    "section": KEYS | {"slides"},
    "part": KEYS - {"picture"} | {"slides", "section"},  # its chapters have the cards
    SUPPLEMENT: {"id", "file", "status", "solutions"},  # neither page, nor card, nor slides
    "td": KEYS,
    "tp": KEYS | {"programming-languages"},
    "exam": KEYS - {"picture"} | {"year", "session"},  # it has no card
    "page": {"file", "status", "short"},  # a page of the site in no chapter (free_pages.py)
}
WHERE = "content/structure.toml"
IMAGES = (".svg", ".png", ".jpg", ".jpeg", ".webp")  # what a browser shows


def check_structure(structure: dict) -> None:
    """The settings of structure.toml that decide what is published, checked for every edition:
    a misspelt one must not leave a file out silently. Those of an exam: exams.declared."""
    _check_entries(structure)
    parts = structure.get("part", [])
    entries = [*structure.get("section", []), *parts, *structure.get(SUPPLEMENT, []),
               *(s for part in parts for s in part.get("section", [])),
               *structure.get("page", []),
               *(t for kind in DOCUMENTS if kind != "exam" for t in structure.get(kind, []))]
    for e in entries:
        if "status" not in e:
            raise AssemblyError(f"{e['file']}: status is missing: 'published' or 'draft'")
        for key in ("status", "solutions"):
            if e.get(key, "draft") not in ("published", "draft"):
                raise AssemblyError(f"{e['file']}: {key} '{e[key]}' is not 'published' or 'draft'")


def _check_entries(structure: dict) -> None:
    """The tables of structure.toml and their keys: none unknown, a label and a file each."""
    for table in structure:
        if table not in KEYS_OF:
            raise AssemblyError(f"{WHERE}: unknown table '{table}': {hint(table, KEYS_OF)}")
    seen: dict[str, str] = {}
    for kind in KEYS_OF:
        _check_table(structure.get(kind, []), kind, kind, seen)


def _check_table(entries: list, kind: str, name: str, seen: dict[str, str]) -> None:
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise AssemblyError(f"{WHERE}: a {kind} is declared by [[{name}]], with two brackets")
    for i, e in enumerate(entries, 1):
        which = next((e[k] for k in ("file", "id") if isinstance(e.get(k), str)), f"number {i}")
        where = f"{WHERE}: [[{name}]] {which}"
        for key in e:
            if key == "programming-languages" and kind != "tp":
                raise AssemblyError(f"{where}: programming-languages is for a practical work (tp)")
            if key not in KEYS_OF[kind]:
                raise AssemblyError(f"{where}: unknown key '{key}': {hint(key, KEYS_OF[kind])}")
        for key in ("id", "file"):
            if key not in KEYS_OF[kind]:
                continue  # nothing refers to a free page by a label
            if not isinstance(e.get(key), str) or not e[key].strip():
                raise AssemblyError(f"{where}: {key} is missing"
                                    + (" (the label of the title of the file)" if key == "id"
                                       else ""))
        if "id" not in e:
            continue
        if e["id"] in seen:
            raise AssemblyError(f"{where}: the id {e['id']} is already the one of "
                                f"{seen[e['id']]}")
        seen[e["id"]] = e["file"]
        if kind == "part":
            _check_table(e.get("section", []), "section", "part.section", seen)


def files_of(root: Path, structure: dict, edition: str) -> list[dict]:
    """The files of the edition, in order: the chapters at the top level ([[section]]), then the
    parts ([[part]]) with theirs, then the chapters of the supplement ([[supplement]]), the
    tutorials, the practical works and the exams. A chapter outside the parts comes before them: in a PDF, a part goes on until the next
    one."""
    check_structure(structure)
    files = [_chapter(root, s, edition) for s in structure.get("section", [])
             if _in_edition(s, edition)]
    documents = _documents(structure, edition)
    for part in structure.get("part", []):
        if _in_edition(part, edition):
            files.append(_chapter(root, part, edition, "part"))
            files += [_chapter(root, s, edition) for s in part.get("section", [])
                      if _in_edition(s, edition)]
    files += [_chapter(root, s, edition, SUPPLEMENT) for s in structure.get(SUPPLEMENT, [])
              if _in_edition(s, edition)]
    files += documents
    for f in files:
        if not (root / "content" / f["file"]).exists():
            raise AssemblyError(f"content/structure.toml: no file content/{f['file']}")
        if "picture" in f:
            _check_picture(root, f)
    return files


def _check_picture(root: Path, f: dict) -> None:
    """The picture of a card: a figure of content/figures/, by its label, or an image of
    content/."""
    picture = f["picture"]
    where = f"{WHERE}: [[{f['kind']}]] {f['file']}: picture = {picture!r}"
    if isinstance(picture, str) and picture.startswith("fig:"):
        try:
            figure_files(root, picture)
        except AssemblyError as e:
            raise AssemblyError(f"{where}: {e}") from None
        return
    if not isinstance(picture, str) or not picture.lower().endswith(IMAGES):
        raise AssemblyError(f"{where}: a figure (fig:...) or an image is expected "
                            f"({', '.join(IMAGES)})")
    if not (root / "content" / picture).is_file():
        raise AssemblyError(f"{where}: no file content/{picture}")


def _in_edition(entry: dict, edition: str) -> bool:
    return edition == "dev" or entry["status"] == "published"


def _chapter(root: Path, s: dict, edition: str, kind: str = "section") -> dict:
    # the solutions of the exercises of a chapter: in the public edition by default
    # (solutions = "draft": the teachers' edition only)
    solutions = s.get("solutions", "published")
    out = {"file": s["file"], "label": s["id"], "kind": kind, "status": s["status"],
           "short": s.get("short", ""), "solutions": solutions,
           "with_solutions": edition == "dev" or solutions == "published"}
    if "picture" in s:
        out["picture"] = s["picture"]
    if s.get("slides"):  # the slides of the chapter, a file of their own (slides.py)
        if not (root / "content" / s["slides"]).exists():
            raise AssemblyError(f"{s['file']}: no slides file content/{s['slides']}")
        out["slides"] = s["slides"]
    return out


def _documents(structure: dict, edition: str) -> list[dict]:
    """Tutorials (td), practical works (tp) and exams: documents of their own."""
    out: list[dict] = []
    for kind in DOCUMENTS:
        for t in structure.get(kind, []):
            exam = {}
            if kind == "exam":  # checked even when it is a draft, which it is by default
                exam, t = exams.declared(t), {"status": "draft", **t}
            if not _in_edition(t, edition):
                continue
            # their solutions are in the public edition only when published
            published = t.get("solutions", "draft") == "published"
            entry = {"file": t["file"], "label": t["id"], "kind": kind,
                     "status": t["status"], "short": t.get("short", ""),
                     "solutions": "published" if published else "draft",
                     "with_solutions": edition == "dev" or published, **exam}
            if "picture" in t:
                entry["picture"] = t["picture"]
            if kind == "tp":
                entry["programming-languages"] = proglang.declared(
                    t.get("programming-languages"), t["file"])
            out.append(entry)
    return out


def translate(root: Path, files: list[dict], language: str) -> None:
    """Read each file from its translation, checked, or in its original language when it has
    none."""
    for f in files:
        tr = translated(f["file"], language)
        if (root / "content" / tr).exists():
            check_translation(root, f["file"], tr)
            f["translation-of"], f["file"] = f["file"], tr
        else:
            f["untranslated"] = True
        if f.get("slides"):  # the slides: translated on their own
            tr = translated(f["slides"], language)
            if (root / "content" / tr).exists():
                f["slides-of"], f["slides"] = f["slides"], tr


def published_solutions(files: list[dict], asts: dict[str, list]) -> set[str]:
    """The exercises whose solutions a tutorial publishes: a tutorial whose solutions are
    published publishes theirs, even when their chapter keeps its own for the teachers."""
    return {attr(b)[2][INCLUDE] for f in files
            if f["kind"] == "td" and f["solutions"] == "published"
            for b in asts[f["file"]] if b["t"] == "Div" and INCLUDE in attr(b)[2]}


def exercises_of_drafts(root: Path, structure: dict, asts: dict) -> set[str]:
    """The exercises of the chapters left out of this edition, for a clearer error."""
    found: set[str] = set()
    for s in [*structure.get("section", []), *structure.get(SUPPLEMENT, []),
              *(x for p in structure.get("part", []) for x in p.get("section", []))]:
        if s["file"] not in asts:
            found |= {brick_kind(b)[1] for b in read_ast(root / "content" / s["file"])
                      if brick_kind(b)[0] == "exercise"}
    return found
