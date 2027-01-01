"""Two builds of the same sources give the same files, byte for byte, so that the public
repository only shows what changed. Here, the notebooks and their archives; for the PDFs, see
render/templates/reproducible.tex.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path


def normalise(notebook: Path) -> None:
    """Make a notebook the same on every machine: its cells are numbered in place of the random
    ids that Quarto gives them, and its kernel has no path, which is the one of the machine that
    built it (Jupyter finds the kernel by its name)."""
    data = json.loads(notebook.read_text(encoding="utf-8"))
    for i, cell in enumerate(data["cells"], 1):
        cell["id"] = f"cell-{i}"
    data.get("metadata", {}).get("kernelspec", {}).pop("path", None)
    notebook.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def archive(folder: Path, target: Path) -> None:
    """The zip of a folder, under its name: the files in order, without their dates (a zip then
    says 1980-01-01, its first day) nor the permissions of this machine."""
    with zipfile.ZipFile(target, "w") as z:
        for f in sorted(p for p in folder.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo(f.relative_to(folder.parent).as_posix())
            info.external_attr = 0o644 << 16
            z.writestr(info, f.read_bytes(), zipfile.ZIP_DEFLATED)
