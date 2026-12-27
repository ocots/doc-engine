"""Two builds of the same sources give the same files, byte for byte, so that the public
repository only shows what changed (ocourses/demo-course.dev#266).

Three things changed at every build: the date in a PDF, the random ids that Quarto gives to the
cells of a notebook, and the dates of the files in an archive.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

ZIP_EPOCH = 315532800  # 1980-01-01, the first date that a zip can hold


def source_date(root: Path, files: list[str]) -> int | None:
    """The date (seconds since 1970) of the last commit that changed one of `files`; None when
    there is none: no git, not a git repository, or files not committed yet."""
    if shutil.which("git") is None:
        return None
    r = subprocess.run(["git", "log", "-1", "--format=%ct", "--", *files], cwd=root,
                       capture_output=True, text=True, check=False)
    out = r.stdout.strip()
    return int(out) if r.returncode == 0 and out else None


def pdf_env(date: int | None) -> dict[str, str]:
    """What tells pdfTeX the date and the identifier to write in a PDF. \\today still follows
    the clock: what a reader sees does not change."""
    return {} if date is None else {"SOURCE_DATE_EPOCH": str(date)}


def stable_notebook(path: Path) -> None:
    """Give the cells ids drawn from their content, not from chance: a cell that did not change
    keeps its id when another one is added before it."""
    notebook = json.loads(path.read_text(encoding="utf-8"))
    seen: dict[str, int] = {}
    for cell in notebook["cells"]:
        if "id" not in cell:  # before nbformat 4.5, a cell has no id
            continue
        content = json.dumps([cell["cell_type"], "".join(cell["source"])])
        name = hashlib.sha256(content.encode()).hexdigest()[:12]
        seen[name] = seen.get(name, 0) + 1
        cell["id"] = name if seen[name] == 1 else f"{name}-{seen[name]}"
    path.write_text(json.dumps(notebook, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def archive(folder: Path, target: Path, date: int | None) -> None:
    """Write the zip of a folder, under its name: the files in order, all with the same date
    (`date`, in UTC), whatever the disk says."""
    stamp = time.gmtime(max(date or 0, ZIP_EPOCH))[:6]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(p for p in folder.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo((Path(folder.name) / f.relative_to(folder)).as_posix(), stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # Unix, for the permissions below
            info.external_attr = (0o100755 if f.stat().st_mode & 0o100 else 0o100644) << 16
            z.writestr(info, f.read_bytes())
