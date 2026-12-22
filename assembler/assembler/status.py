"""The status of a build, stated once (oresearchlab conventions, STA1 and STA2).

The work declares in content/metadata.toml the version of the conventions it follows
(`conventions = "X.Y.Z"`) and pins the submodule conventions/ on the tag vX.Y.Z. The
stage of a build is computed from the version of the work (STG1): a build made from a tag
vX.Y.Z is that version, `working` in 0.x and `reviewed` from 1.0.0; any other build is
`development`. The label and the sentence of each stage come from conventions/stages.toml:
nothing is written here.

Checks: the declaration exists and is a version; stages.toml is there; the declared version
and the tag of the submodule agree. A disagreement is an error when the build is made from
a version tag (a release), a warning otherwise.
"""

from __future__ import annotations

import re
import subprocess
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


@dataclass
class Status:
    stage: str              # development, working or reviewed
    label: str              # from stages.toml
    text: str               # from stages.toml
    version: str | None     # the version of the work, None for a development build
    after: str | None       # for a development build: the last version tag before it
    conventions: str        # the version of the conventions declared by the work
    rules: str              # link to the rules at that version

    def asdict(self) -> dict:
        return asdict(self)

    def markdown(self) -> str:
        """The status line, in Markdown, for the site, the PDF and the README."""
        if self.version:
            head = f"**{self.label} {self.version}**"
        elif self.after:
            head = f"**{self.label}** (after {self.after})"
        else:
            head = f"**{self.label}** (no version released yet)"
        follows = f"follows the [oresearchlab conventions v{self.conventions}]({self.rules})"
        return f"{head} · {follows} · {self.text}"


def _git(cwd: Path, *args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def tag_of(repo: Path) -> str | None:
    """The version tag vX.Y.Z on the commit checked out in repo, without the v, if any."""
    out = _git(repo, "tag", "--points-at", "HEAD")
    tags = [t[1:] for t in (out or "").split() if t.startswith("v") and VERSION.match(t[1:])]
    return max(tags, key=lambda t: tuple(map(int, t.split(".")))) if tags else None


def last_tag(repo: Path) -> str | None:
    """The most recent version tag reachable from HEAD, with its v, if any."""
    return _git(repo, "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*.[0-9]*.[0-9]*")


def stage_of(version: str | None) -> str:
    if version is None:
        return "development"
    return "working" if VERSION.match(version).group(1) == "0" else "reviewed"


def compute(meta: dict, stages: dict, version: str | None, after: str | None,
            pinned: str | None) -> tuple[Status | None, list[str], list[str]]:
    """The status, and the errors and warnings, from values already read (testable)."""
    errors: list[str] = []
    warnings: list[str] = []
    declared = meta.get("conventions")
    if not isinstance(declared, str) or not VERSION.match(declared):
        errors.append('content/metadata.toml: declare the version of the conventions followed, '
                      'conventions = "X.Y.Z" (oresearchlab conventions, STA1)')
        return None, errors, warnings
    stage = stage_of(version)
    entry = stages.get("stage", {}).get(stage)
    if entry is None:
        errors.append(f"conventions/stages.toml: no stage '{stage}'")
        return None, errors, warnings
    if pinned != declared:
        where = f"on v{pinned}" if pinned else "not on a version tag"
        msg = (f"the work declares the conventions v{declared}, but the submodule conventions/ "
               f"is {where} (oresearchlab conventions, STA1)")
        (errors if version else warnings).append(msg)
    rules = stages.get("links", {}).get("rules", "").replace("{conventions}", declared)
    status = Status(stage, entry["label"], entry["text"], version,
                    None if version else after, declared, rules)
    return status, errors, warnings


def load(root: Path, meta: dict) -> tuple[Status | None, list[str], list[str]]:
    """Read the stages, the tags of the work and of the submodule, and compute the status."""
    path = root / "conventions/stages.toml"
    if not path.exists():
        return None, ["conventions/stages.toml is missing: git submodule update --init"], []
    stages = tomllib.loads(path.read_text())
    return compute(meta, stages, tag_of(root), last_tag(root), tag_of(root / "conventions"))
