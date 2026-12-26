"""The Lean library of the repository: its compiled packages, shared by every checkout, and the
status of its declarations, which the assembler reads (./build lean)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import tomllib
from pathlib import Path

import console
import host
from host import BuildError, say, step, tr

LEAN = host.ROOT / "lean"
LEAN_STATUS = host.INTERNAL / "lean" / "status.json"
# The compiled packages of Lean (Mathlib: 7 GB) are shared by every checkout and worktree
# whose lake-manifest.json asks for the same versions: lean/.lake/packages is a link to a
# folder of this store. OCOTS_LEAN_STORE overrides the place.
LEAN_STORE = Path(os.environ.get("OCOTS_LEAN_STORE", "~/.cache/ocots/lean")).expanduser()


def lean_sources() -> list[Path]:
    return [*host.files_under("tools/lean"),
            *(f for f in host.files_under("lean") if f.suffix == ".lean"
              or f.name in ("lakefile.toml", "lean-toolchain", "lake-manifest.json"))]


def lean_store() -> Path:
    """The folder of the store for the versions of lean/lake-manifest.json and lean-toolchain."""
    manifest = json.loads((LEAN / "lake-manifest.json").read_text())
    versions = sorted((p["name"], p["rev"]) for p in manifest["packages"])
    toolchain = (LEAN / "lean-toolchain").read_text().strip()
    key = hashlib.sha1(json.dumps([toolchain, versions]).encode()).hexdigest()[:12]
    return LEAN_STORE / key


def share_lean_packages() -> None:
    """Make lean/.lake/packages a link to the store, so that the compiled packages exist once.

    A real folder already there is adopted by the store when the store has none for these
    versions (nothing is downloaded again), and removed otherwise (the store has the same
    versions). The folder's .used is touched at every build: `./build prune` removes what
    has not been used for a while.
    """
    packages = LEAN / ".lake" / "packages"
    store = lean_store()
    shared = store / "packages"
    if not packages.is_symlink():
        shared.parent.mkdir(parents=True, exist_ok=True)
        if packages.exists():
            if shared.exists():
                step(tr("Lean: removing the copy of the packages of this checkout (shared: {path})",
                        path=shared))
                shutil.rmtree(packages)
            else:
                step(tr("Lean: the packages of this checkout become the shared ones: {path}",
                        path=shared))
                shutil.move(str(packages), str(shared))
        shared.mkdir(exist_ok=True)
        packages.parent.mkdir(exist_ok=True)
        packages.symlink_to(shared)
    (store / ".used").touch()


def source_of(lines: list[str], first: int, last: int, value: list[int] | None) -> dict:
    """The code of a declaration and, given the place (line, column) where its proof starts, its
    statement and its proof apart."""
    code = "\n".join(lines[first - 1:last])
    if value is None:
        return {"code": code}
    line, column = value
    before = "\n".join([*lines[first - 1:line - 1], lines[line - 1][:column]])
    statement = before.rstrip()
    return {"code": code, "statement": statement, "proof": code[len(statement):]}


def lean_status(force: bool = False) -> None:
    """Build the Lean library and write the status of all its declarations.

    Done again only when a Lean source changed. The assembler checks the links and the axioms.
    """
    if not host.build_settings().lean:
        if force:
            say(tr("Lean: off in build.toml ([steps] lean)"))
        return
    share_lean_packages()
    fp = host.fingerprint(lean_sources())
    if not force and LEAN_STATUS.exists() and json.loads(LEAN_STATUS.read_text()).get("fingerprint") == fp:
        return
    if shutil.which("lake") is None:
        raise BuildError("lake is not installed (Lean, through elan): see lean/README.md")
    t = time.time()
    manifest = json.loads((LEAN / "lake-manifest.json").read_text())
    needs_mathlib = any(p["name"] == "mathlib" for p in manifest["packages"])
    if needs_mathlib and not (LEAN / ".lake/packages/mathlib/.lake/build").exists():
        step(tr("Lean: downloading the compiled Mathlib (once)"))
        host.run(["lake", "exe", "cache", "get"], cwd=LEAN, quiet=False)
    with host.REPORT.working(tr("Lean: checking the library…")):
        host.run(["lake", "build"], cwd=LEAN)
    lakefile = tomllib.loads((LEAN / "lakefile.toml").read_text())
    roots = [r for lib in lakefile.get("lean_lib", [])
             for r in lib.get("roots", [lib["name"]])]
    query = (host.ROOT / "tools/lean/query.lean").read_text()
    query = re.sub(r"^-- IMPORTS$", "\n".join(f"import {r}" for r in roots), query, count=1,
                   flags=re.MULTILINE)
    query = re.sub(r"^ *-- ROOTS$", "    " + ", ".join(f"`{r}" for r in roots), query, count=1,
                   flags=re.MULTILINE)
    LEAN_STATUS.parent.mkdir(parents=True, exist_ok=True)
    qfile = LEAN_STATUS.parent / "query.lean"
    qfile.write_text(query)
    with console.progress(tr("Lean: reading the statements and the axioms…")):
        r = subprocess.run(["lake", "env", "lean", str(qfile)], cwd=LEAN, text=True,
                           capture_output=True, check=False)
    if r.returncode != 0:
        host.show_failure(r.stdout + r.stderr)
        raise BuildError("the Lean status query failed")
    decls = {}
    for line in r.stdout.splitlines():
        if line.startswith("OCOTS-LEAN "):
            d = json.loads(line.removeprefix("OCOTS-LEAN "))
            name = d.pop("name")
            d["file"] = "lean/" + d["module"].replace(".", "/") + ".lean"
            lines = (host.ROOT / d["file"]).read_text().splitlines()
            value = d.pop("value")  # of a definition, the value is part of what it says
            d |= source_of(lines, d["first"], d["last"], value if d["kind"] == "theorem" else None)
            decls[name] = d
    mathlib = next((p.get("inputRev") or p["rev"] for p in manifest["packages"]
                    if p["name"] == "mathlib"), "")
    LEAN_STATUS.write_text(json.dumps({
        "fingerprint": fp, "toolchain": (LEAN / "lean-toolchain").read_text().strip(),
        "mathlib": mathlib, "declarations": decls}, indent=1, ensure_ascii=False))
    host.REPORT.result(tr("Lean: {n} declarations checked", n=len(decls)), time.time() - t)
    host.REPORT.detail(str(LEAN_STATUS.relative_to(host.ROOT)))
