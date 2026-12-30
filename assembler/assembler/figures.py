"""Figures: everything is computed from the label, by convention.

    fig:<name>  ->  content/figures/<name>.tex   pgfplots/TikZ source (PDF, and SVG for the site)
                    content/figures/<name>.ojs   optional: interactive version (Observable JS)
                    data/<file>.csv              the tables the .tex reads, by their file name
                    code/experiments/<stem>.jl   the script that writes data/<stem>.csv or
                                                 data/<stem>-<part>.csv

A figure brick declares nothing: its variants are its renderings, `static` and, when the .ojs
file exists, `interactive`. The caption is the content of the brick, shared by both.
"""

from __future__ import annotations

import re
from pathlib import Path

from .tree import AssemblyError, Warning_

CSV = re.compile(r"\{([A-Za-z0-9_.-]+\.csv)\}")


def script_of(root: Path, csv: str) -> str | None:
    """code/experiments/<stem>.jl for data/<stem>.csv or data/<stem>-<part>.csv."""
    parts = csv.removesuffix(".csv").split("-")
    for k in range(len(parts), 0, -1):
        script = Path("code/experiments") / ("-".join(parts[:k]) + ".jl")
        if (root / script).exists():
            return str(script)
    return None


def figure_files(root: Path, label: str) -> dict:
    name = label.split(":", 1)[1]
    tex = Path("content/figures") / f"{name}.tex"
    if not (root / tex).exists():
        raise AssemblyError(f"{label}: no file {tex}")
    info: dict = {"tex": str(tex), "data": [], "scripts": []}
    for csv in sorted(set(CSV.findall((root / tex).read_text()))):
        data = Path("data") / csv
        if not (root / data).exists():
            raise AssemblyError(f"{label}: {tex} reads {data}, which does not exist")
        script = script_of(root, csv)
        if script is None:
            raise AssemblyError(f"{label}: no script code/experiments/<stem>.jl writes {data}")
        info["data"].append(str(data))
        if script not in info["scripts"]:
            info["scripts"].append(script)
    ojs = Path("content/figures") / f"{name}.ojs"
    if (root / ojs).exists():
        info["ojs"] = str(ojs)
        for csv in sorted(set(re.findall(r"([A-Za-z0-9_.-]+\.csv)", (root / ojs).read_text()))):
            if f"data/{csv}" not in info["data"]:
                raise AssemblyError(f"{label}: {ojs} reads {csv}, which the static figure "
                                    "does not read: both must show the same data")
    return info


def unused_files(root: Path, figures: list[dict]) -> list[str]:
    """Figure sources, data and scripts that no figure of the edition uses (warnings)."""
    used = {f for info in figures for f in [info["tex"], info.get("ojs"), *info["data"],
                                            *info["scripts"]] if f}
    found = [p.relative_to(root).as_posix() for pattern in
             ("content/figures/*.tex", "content/figures/*.ojs", "data/*.csv",
              "code/experiments/*.jl") for p in sorted(root.glob(pattern))]
    return [Warning_(f"{f} is used by no figure", file=f) for f in found
            if f not in used and not f.endswith("/common.jl")]
