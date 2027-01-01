"""./build data --check: do the data of data/ still match the scripts that write them?

The scripts of code/experiments/ run in a copy of code/ next to an empty data/, in a temporary
folder; then each CSV of data/ is compared with the new one: text exactly, numbers within a
tolerance (agent-rules, open-documents.md, RPR4). data/ is never written.

The tolerance is the one below, unless data/<name>.toml states another for data/<name>.csv:

    [check]
    rtol = 1e-3   # relative to the larger of the two values
    atol = 0.0    # absolute; a difference within either one is accepted

It does not depend on `[steps] julia` of build.toml: a check that did nothing would look passed.
"""

from __future__ import annotations

import csv
import hashlib
import math
import shutil
import subprocess
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

import console
import host
from assembler import figures
from host import BuildError, step, tr

EXPERIMENTS = "code/experiments"
SHARED = "common.jl"


@dataclass(frozen=True)
class Tolerance:
    rtol: float = 1e-8
    atol: float = 1e-12

    def accepts(self, a: float, b: float) -> bool:
        if math.isnan(a) or math.isnan(b):
            return math.isnan(a) and math.isnan(b)
        return math.isclose(a, b, rel_tol=self.rtol, abs_tol=self.atol)


def tolerance(sidecar: Path) -> Tolerance:
    """The tolerance that a sidecar states; the default one without the file or its [check]."""
    if not sidecar.is_file():
        return Tolerance()
    where = f"data/{sidecar.name}"
    try:
        table = tomllib.loads(sidecar.read_text(encoding="utf-8")).get("check", {})
    except tomllib.TOMLDecodeError as e:
        raise BuildError(f"{where}: {e}") from e
    if not isinstance(table, dict) or table.keys() - {"rtol", "atol"}:
        raise BuildError(tr("{file}: [check] has only rtol and atol", file=where))
    for key, value in table.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not 0 <= value < math.inf or (key == "rtol" and value >= 1):
            raise BuildError(tr("{file}: [check] {key} must be a number, zero or more "
                                "(rtol: less than 1)", file=where, key=key))
    return Tolerance(**table)


def rows(path: Path) -> list[list[str]]:
    """The cells of a table, without its comments (#) and its blank lines."""
    lines = [l for l in path.read_text(encoding="utf-8-sig").splitlines()
             if l.strip() and not l.lstrip().startswith("#")]
    if not lines:
        return []
    separator = next((c for c in ",;\t" if c in lines[0]), None)
    table = csv.reader(lines, delimiter=separator) if separator else map(str.split, lines)
    return [[cell.strip() for cell in row] for row in table]


def number(cell: str) -> float | None:
    try:
        return float(cell)
    except ValueError:
        return None


def compare(old: Path, new: Path, tol: Tolerance) -> list[str]:
    """What differs between two tables, a line per column."""
    before, after = rows(old), rows(new)
    if not before or not after:
        return [] if before == after else [tr("one of the two tables is empty")]
    if len(before[0]) != len(after[0]) or any(
            a != b and (number(a) is None or number(b) is None)
            for a, b in zip(before[0], after[0])):
        return [tr("the columns are {old}, the script writes {new}",
                   old=", ".join(before[0]), new=", ".join(after[0]))]
    if len(before) != len(after):
        return [tr("{old} rows, the script writes {new}", old=len(before) - 1, new=len(after) - 1)]
    for i, (a, b) in enumerate(zip(before, after)):
        if len(a) != len(b):
            return [tr("row {row}: {old} cells, the script writes {new}", row=i,
                       old=len(a), new=len(b))]
    # a table without a header: its first row is made of values too
    has_header = any(number(cell) is None for cell in before[0])
    found = []
    for column in range(max(map(len, before))):
        name = before[0][column] if has_header and column < len(before[0]) else str(column + 1)
        differ = []  # (size of the difference, row, old, new)
        for i, (a, b) in enumerate(zip(before, after)):
            if column >= len(a) or a[column] == b[column]:
                continue
            x, y = number(a[column]), number(b[column])
            if x is None or y is None:
                differ.append((math.inf, i, a[column], b[column]))
            elif not tol.accepts(x, y):
                gap = abs(x - y)
                differ.append((math.inf if math.isnan(gap) else gap, i, a[column], b[column]))
        if differ:
            gap, i, a, b = max(differ, key=lambda d: d[0])
            found.append(tr("column {name}: {n} different, the most on row {row}: "
                            "{old}, the script writes {new}", name=name, n=len(differ),
                            row=i if has_header else i + 1, old=a or '""', new=b or '""')
                         + (f" ({gap:.3g})" if gap < math.inf else ""))
    return found


def state(folder: Path) -> dict[str, str]:
    return {f.relative_to(folder).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(folder.rglob("*")) if f.is_file()}


def execute(copy: Path) -> dict[str, str]:
    """Run the scripts in the copy; the output of each one that fails, by its name."""
    folder = copy / EXPERIMENTS
    scripts = [s for s in sorted(folder.glob("*.jl")) if s.name != SHARED]
    if not scripts:
        return {}
    if shutil.which("julia", path=host.ENV.get("PATH")) is None:
        raise BuildError(tr("julia is not installed: the scripts of {folder} need it",
                            folder=EXPERIMENTS))
    julia = ["julia"]
    if (folder / "Project.toml").exists():  # without it, the scripts use no package
        julia.append("--project=.")
        host.run([*julia, "-e", "using Pkg; Pkg.instantiate()"], cwd=folder)
    failed = {}
    for script in scripts:  # in this order, as ./build data: one may read what another wrote
        step(tr("experiment: {name}", name=script.name))
        r = subprocess.run([*julia, script.name], cwd=folder, env=host.ENV, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        if r.returncode != 0:
            failed[script.name] = r.stdout or ""
    return failed


def run() -> None:
    """Compare data/ with what the scripts write; stop with an error when they differ."""
    data = host.ROOT / "data"
    tables = {f.name for f in data.glob("*.csv")}
    if not tables and not (host.ROOT / EXPERIMENTS).is_dir():
        host.say(tr("no experiments (code/experiments)"))
        return
    tolerances = {name: tolerance(data / name.replace(".csv", ".toml")) for name in tables}
    before = state(data)
    found: list[str] = []
    with tempfile.TemporaryDirectory(prefix="data-check-") as tmp:
        copy = Path(tmp).resolve()
        (copy / "data").mkdir()
        if (host.ROOT / "code").is_dir():
            shutil.copytree(host.ROOT / "code", copy / "code", symlinks=True)
        failed = execute(copy)
        for name, output in failed.items():
            console.error(f"✗ {name}", prefix=False)
            host.show_failure(output, tail=40)
            found.append(tr("{script} failed", script=f"{EXPERIMENTS}/{name}"))
        written = {f.name for f in (copy / "data").glob("*.csv")}
        for name in sorted(tables | written):
            script = figures.script_of(host.ROOT, name)
            if script and Path(script).name in failed:
                continue  # said above; what it wrote before it stopped means nothing
            if name not in written:
                found.append(f"data/{name}: " + tr("no script writes it"))
            elif name not in tables:
                found.append(f"data/{name}: " + tr("a script writes it, and it is not in data/"))
            else:
                found += [f"data/{name}: {what}" for what in
                          compare(data / name, copy / "data" / name, tolerances[name])]
                sidecar = copy / "data" / name.replace(".csv", ".toml")
                if sidecar.is_file() and tolerance(sidecar) != tolerances[name]:
                    console.warning(tr("{file}: its script writes another [check]: ./build data "
                                       "would change the tolerance", file=f"data/{sidecar.name}"))
    after = state(data)
    found += [f"data/{name}: " + tr("a script changed it in the repository: it must find data/ "
                                    "from its own place") for name in sorted(before.keys() | after.keys())
              if before.get(name) != after.get(name)]
    for line in found:
        console.error(f"✗ {line}", prefix=False)
    if found:
        raise BuildError(tr("the data do not match their scripts (differences: {n})", n=len(found)))
    console.ok("✓ " + (tr("1 table matches its script") if len(tables) == 1
                       else tr("{n} tables match their scripts", n=len(tables))))
