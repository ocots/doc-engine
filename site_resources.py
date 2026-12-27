"""The resources of the site: the files that Quarto copies as they are, declared in the Quarto
project (project: resources), such as the pages of activities and the scripts they load.

No page includes them, so they are not inputs of a page: build.py follows them apart. Quarto
copies them all whenever it renders a page, whatever the page, but only those newer than their
copy, and it never removes a copy: `forget` does what is missing.
"""

from __future__ import annotations

import re
from pathlib import Path

import host

# The second one is written by the assembler (the short addresses of the activities).
PROJECT = ["_quarto.yml", "_quarto-review.yml"]
GENERATED = "_quarto-generated.yml"
# The folders of render/ that the build writes: `serve` does not watch them.
WRITTEN = ("generated/", "engine/")


def declared(text: str) -> list[str]:
    """The patterns of `project: resources` in the text of a Quarto project file: a list, one
    item per line or in brackets, or a single pattern."""
    block = re.search(r"^project:[ \t]*(?:#.*)?\n((?:[ \t]+.*\n|[ \t]*(?:#.*)?\n)*)", text + "\n",
                      re.MULTILINE)
    found = block and re.search(
        r"^([ \t]+)resources:[ \t]*(.*)\n((?:\1[ \t]*-[ \t].*\n|[ \t]*(?:#.*)?\n)*)",
        block.group(1), re.MULTILINE)
    if not found:
        return []
    inline = _scalar(found.group(2))
    if inline.startswith("["):
        items = inline.strip("[]").split(",")
    elif inline:
        items = [inline]
    else:
        items = re.findall(r"^[ \t]*-[ \t]+(.*)$", found.group(3), re.MULTILINE)
    return [item for item in map(_scalar, items) if item]


def _scalar(text: str) -> str:
    return re.sub(r"(^|\s+)#.*$", "", text.strip()).strip().strip("\"'")


def _patterns(*names: str) -> list[str]:
    return [p for name in names if (host.RENDER / name).exists()
            for p in declared((host.RENDER / name).read_text())]


def _match(folder: Path, pattern: str) -> set[str]:
    """The files of a folder that a pattern names, as Quarto reads it: from the root of the
    project after a "/", else at any depth; a folder stands for all that it holds."""
    anchored = pattern.startswith("/")
    pattern = pattern.strip("/").removeprefix("./")
    found = set()
    for path in folder.glob(pattern if anchored else f"**/{pattern}"):
        found |= {f.relative_to(folder).as_posix()
                  for f in (path.rglob("*") if path.is_dir() else [path]) if f.is_file()}
    # the built sites and the caches are in render/ too
    return {f for f in found if not f.startswith(("_", ".")) and not f.endswith(".DS_Store")}


def _files(folder: Path, patterns: list[str]) -> set[str]:
    kept: set[str] = set()
    for pattern in patterns:
        if not pattern.startswith("!"):
            kept |= _match(folder, pattern)
    for pattern in patterns:
        if pattern.startswith("!"):
            kept -= _match(folder, pattern[1:])
    return kept


def files() -> list[Path]:
    """The resources of the site, those that the build writes included."""
    return [host.RENDER / f for f in sorted(_files(host.RENDER, _patterns(*PROJECT, GENERATED)))]


def watched() -> list[Path]:
    """The resources that someone writes."""
    return [host.RENDER / f for f in sorted(_files(host.RENDER, _patterns(*PROJECT)))
            if not f.startswith(WRITTEN)]


def forget(output: Path, changed: set[str]) -> None:
    """Remove from a built site the copies of the resources CHANGED (paths in the repository),
    which Quarto then copies whatever their dates, and those whose resource is gone."""
    prefix = host.RENDER.relative_to(host.ROOT).as_posix() + "/"
    old = {f.removeprefix(prefix) for f in changed}
    # only the patterns that name a place: "*.js" would also match the libraries of Quarto and
    # the sites of the translations
    placed = [p for p in _patterns(*PROJECT, GENERATED) if re.match(r"/[^*?\[{(/]+(/|$)", p)]
    for f in _files(output, placed):
        if not (host.RENDER / f).exists():
            old.add(f)
    for f in old:
        (output / f).unlink(missing_ok=True)
