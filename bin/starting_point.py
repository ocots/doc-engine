"""What a new repository starts with, for bin/new and for the host of bin/test."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
STYLE = "render/ocots-style"
KINDS = sorted(d.name for d in (ENGINE / "kinds").iterdir() if d.is_dir())
NOT_COPIED = shutil.ignore_patterns(".git", "__pycache__", ".DS_Store")


def git(folder: Path, *args: str) -> str:
    """The output of a git command in FOLDER; subprocess.CalledProcessError if it fails."""
    return subprocess.run(["git", *args], cwd=folder, text=True, check=True,
                          capture_output=True).stdout.strip()


def copy_example(folder: Path, kind: str) -> None:
    """Copy the example of KIND into FOLDER: what every document shares, then the rest.

    Not the style: it is a submodule of the engine here, and of the new repository there."""
    def ignored(directory: str, names: list[str]) -> set[str]:
        style = {n for n in names if Path(directory, n) == ENGINE / "example" / STYLE}
        return NOT_COPIED(directory, names) | style

    shutil.copytree(ENGINE / "example", folder, ignore=ignored, dirs_exist_ok=True)
    shutil.copytree(ENGINE / "kinds" / kind, folder, ignore=NOT_COPIED, dirs_exist_ok=True)


def start_git(folder: Path) -> None:
    """Make FOLDER a git repository that runs its own hook, the check of personal data."""
    git(folder, "init", "-q", "-b", "main")
    git(folder, "config", "core.hooksPath", ".githooks")
