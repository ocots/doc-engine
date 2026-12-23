"""What the engine gives to the repository that uses it: its files for Quarto, its views.

Quarto reads and publishes only what is under render/, so the filter, the LaTeX templates
and the scripts of the pages (render/ of the engine) are installed in render/engine/ at
every assembly: generated, never committed, never edited there.

The views of the engine (views/) are the defaults; views/<name>.toml of the repository
replaces the one of the same name, and may add others.
"""

from __future__ import annotations

import shutil
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[2]
INSTALLED = "engine"  # in render/


def install(render: Path) -> None:
    """Make render/engine/ the same as render/ of the engine; a file already the same is not
    written again."""
    source, target = ENGINE / "render", render / INSTALLED
    wanted = {f.relative_to(source) for f in source.rglob("*")
              if f.is_file() and f.name != ".DS_Store"}
    for f in sorted(target.rglob("*")) if target.exists() else []:
        if f.is_file() and f.relative_to(target) not in wanted:
            f.unlink()
    for rel in sorted(wanted):
        file = target / rel
        content = (source / rel).read_bytes()
        if not file.is_file() or file.read_bytes() != content:
            file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, file)


def view_files(root: Path, pdf: str, kinds: set[str]) -> list[Path]:
    """The views of a repository, in the order of their file names: its own, and those of the engine for the documents
    it has (its main PDF, the tutorials, practical works and exams among the KINDS of its files)."""
    used = {"site", "slides", pdf}
    if "td" in kinds:
        used |= {"td", "td-corrige"}
    if "exam" in kinds:
        used |= {"exam", "exam-corrige"}
    if "tp" in kinds:
        used |= {"notebook", "notebook-corrige"}
    files = {f.stem: f for f in (ENGINE / "views").glob("*.toml") if f.stem in used}
    files |= {f.stem: f for f in (root / "views").glob("*.toml")}
    if pdf not in files:
        raise ValueError(f"content/metadata.toml: pdf = {pdf!r}, but there is no view "
                         f"views/{pdf}.toml, here or in the engine")
    return sorted(files.values(), key=lambda f: f.name)
