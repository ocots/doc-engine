"""The pages of the site that are in no chapter: how to install the tools of the practical works,
for instance. Each one is a [[page]] of structure.toml, and an item of the group "Resources" of
the menu. It is only text: it has no number, no exercise of its own, and it is in no PDF.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .tree import AssemblyError, translated

TITLE = re.compile(r"#\s+(.+?)\s*(?:\{[^{}]*\})?\s*$")


@dataclass(frozen=True)
class FreePage:
    name: str  # of its file, without the extension: the address of the page is <name>.html
    file: str  # in content/
    title: str
    menu: str
    text: str  # without its title, which the page shows itself
    untranslated: bool = False


def load(root: Path, structure: dict, edition: str, language: str, original: str) -> list[FreePage]:
    """The free pages of the edition, in order (structure.toml is already checked: edition.py)."""
    out = []
    for entry in structure.get("page", []):
        if edition != "dev" and entry["status"] != "published":
            continue
        file = entry["file"]
        path = root / "content" / file
        if not path.is_file():
            raise AssemblyError(f"content/structure.toml: no file content/{file}")
        translation = root / "content" / translated(file, language)
        missing = language != original and not translation.is_file()
        if language != original and not missing:
            path = translation
        first, _, text = path.read_text().lstrip().partition("\n")
        title = TITLE.match(first)
        if not title:
            raise AssemblyError(f"{path.relative_to(root / 'content')}: the first line is not its "
                                "title (# Title)")
        # the short title is in the language of the course
        short = entry.get("short", "") if language == original or missing else ""
        out.append(FreePage(Path(file).stem, file, title[1], short or title[1], text, missing))
    return out
