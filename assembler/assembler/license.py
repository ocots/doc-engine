"""The license of the content (issue #106), stated once in content/metadata.toml:

    [license]
    name = "CC BY 4.0"
    url = "https://creativecommons.org/licenses/by/4.0/"

Its full statement (which part is under which license, the code, the third-party files) is
LICENSE.md, at the root; the publication copies that file as it is. The two must agree: the
file links to the address given here. Every page of the site carries the license in its
head, <link rel="license">, the standard element, which the footer of ocots-style reads.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from pathlib import Path

FILE = "LICENSE.md"


@dataclass
class License:
    name: str
    url: str

    def link(self) -> str:
        """The element of the head of a page."""
        return (f'<link rel="license" href="{html.escape(self.url)}" '
                f'title="{html.escape(self.name)}">')


def load(root: Path, meta: dict) -> License | None:
    """The license of the course, None when it declares none. ValueError when it is
    incomplete, or when LICENSE.md does not state it."""
    table = meta.get("license")
    if table is None:
        return None
    where = "content/metadata.toml: [license]"
    if not isinstance(table, dict):
        raise ValueError(f"{where} must be a table with name and url")
    for key in ("name", "url"):
        if not isinstance(table.get(key), str) or not table[key].strip():
            raise ValueError(f"{where}: no {key}")
    license = License(table["name"].strip(), table["url"].strip())
    if not license.url.startswith("https://"):
        raise ValueError(f"{where}: url must start with https://")
    file = root / FILE
    if not file.is_file():
        raise ValueError(f"{where}: no file {FILE} at the root")
    text = file.read_text()
    if license.url not in text or license.name not in text:
        raise ValueError(f"{FILE} does not state the license of content/metadata.toml: "
                         f"{license.name}, {license.url}")
    return license
