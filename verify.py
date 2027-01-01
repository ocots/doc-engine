"""./build verify: run the scripts of code/checks/, each of which checks a statement of the course.

One script per statement, named after its label (`def:tir` is `def-tir.jl`), as the rules of the
author ask (agent-rules, open-documents.md, VRF). Each script runs in its own process and fails
when its claim is false; a few run at a time. `common.jl` is shared by the others, not run.

It does not depend on `[steps] julia` of build.toml: the scripts need no package unless the folder
has a Project.toml, and a course that turned the Julia step off still wants its checks run.
"""

from __future__ import annotations

import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import console
import host
from host import BuildError, say, step, tr

CHECKS = "code/checks"
OLDER_NAME = "code/verifications"
SHARED = "common.jl"
# a label is written in braces: {#def:tir}, {#exo:x .unnumbered}, never in a link
LABEL = re.compile(r"\{[^}\n]*#([a-z]+:[\w-]+)")


def labels(root: Path) -> set[str]:
    """The labels of the statements and the sections of the course (content/**/*.qmd)."""
    return {m for f in sorted((root / "content").rglob("*.qmd"))
            for m in LABEL.findall(f.read_text(encoding="utf-8"))}


def execute(julia: list[str], script: Path) -> subprocess.CompletedProcess:
    return subprocess.run([*julia, script.name], cwd=script.parent, env=host.ENV, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)


def run(only: str | None = None) -> None:
    """Run the scripts of code/checks/, or those whose name contains `only`; stop with an error
    when one fails, or when none matches. A folder that does not exist is not an error."""
    if (host.ROOT / OLDER_NAME).exists():
        raise BuildError(tr("{older} is the older name of {new}: rename it with git mv {older} {new}",
                            older=OLDER_NAME, new=CHECKS))
    folder = host.ROOT / CHECKS
    if not folder.is_dir():
        say(tr("no checks (code/checks)"))
        return
    scripts = [s for s in sorted(folder.glob("*.jl")) if s.name != SHARED]
    chosen = [s for s in scripts if not only or only in s.name]
    if only and not chosen:
        raise BuildError(tr("no script of code/checks contains '{word}'", word=only))
    known = {label.replace(":", "-") for label in labels(host.ROOT)}
    for script in chosen:
        if script.stem not in known:
            console.warning(tr("{name} is not the label of a statement or a section of the course",
                               name=script.name))
    julia = ["julia"]
    if (folder / "Project.toml").exists():  # without it, the scripts use no package
        julia.append("--project=.")
        host.run([*julia, "-e", "using Pkg; Pkg.instantiate()"], cwd=folder)
    step(tr("checks: {n} scripts", n=len(chosen)))
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(lambda script: execute(julia, script), chosen))
    failed = [(script, r) for script, r in zip(chosen, results) if r.returncode != 0]
    for script, r in failed:
        console.error(f"✗ {script.name}", prefix=False)
        host.show_failure(r.stdout or "", tail=40)
    if failed:
        raise BuildError(tr("{failed} of {n} scripts of code/checks failed",
                            failed=len(failed), n=len(chosen)))
    console.ok("✓ " + (tr("1 script passed") if len(chosen) == 1
                       else tr("{n} scripts passed", n=len(chosen))))
