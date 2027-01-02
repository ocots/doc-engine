"""Colab opens the notebook of a practical work alone, without the other files of its folder.
The notebook therefore starts with a cell that does nothing elsewhere: on Colab it downloads
those files from the public repository and installs the Python packages that Colab lacks."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

PYTHON = """\
# {comment}
import sys

if "google.colab" in sys.modules:
    import subprocess
    import urllib.request
    from importlib import metadata

    for name in {files}:
        urllib.request.urlretrieve("{base}" + name, name)
    installed = {{d.metadata["Name"].lower() for d in metadata.distributions()}}
    missing = [p for p in {packages} if p.lower() not in installed]
    if missing:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *missing])"""

# the packages of Julia are installed by the notebook itself, from the Project.toml downloaded
JULIA = """\
# {comment}
using Downloads

if haskey(ENV, "COLAB_RELEASE_TAG")
    for name in {files}
        Downloads.download("{base}" * name, name)
    end
end"""

COMMENT = {"en": "On Colab only: fetches the files of this practical work.",
           "fr": "Sur Colab seulement : récupère les fichiers de ce TP."}


def packages(source: Path) -> list[str]:
    """The names of the direct dependencies of a practical work in Python."""
    project = source / "pyproject.toml"
    if not project.exists():
        return []
    dependencies = tomllib.loads(project.read_text()).get("project", {}).get("dependencies", [])
    return [re.match(r"[A-Za-z0-9._-]+", d.strip())[0] for d in dependencies]


def add_cell(notebook: Path, *, base: str, files: list[str], python: bool,
             packages: list[str], language: str) -> None:
    """Puts the cell of Colab first in the notebook; nothing to add without files."""
    if not files:
        return
    source = (PYTHON if python else JULIA).format(
        comment=COMMENT.get(language, COMMENT["en"]), base=base,
        files=json.dumps(files), packages=json.dumps(packages))
    data = json.loads(notebook.read_text(encoding="utf-8"))
    data["cells"].insert(0, {"cell_type": "code", "execution_count": None, "metadata": {},
                             "outputs": [], "source": source.splitlines(keepends=True)})
    notebook.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
