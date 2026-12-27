"""The host repository, for build.py and the modules beside it: its folders, languages and
settings, and how to run a command in it and speak to its user.

The state that the commands share is here and only here (REPORT, ENV): the other modules read
it as `host.REPORT`, so that a value replaced here, by `main` or by a test, is replaced for all.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import console
import report
import search_index  # noqa: F401  puts the assembler on the path
import settings
from assembler import quarto

ENGINE = Path(__file__).resolve().parent
ROOT = ENGINE.parent
RENDER = ROOT / "render"
OUT = ROOT / "out"
INTERNAL = OUT / "internal"
FAILURE_LOG = INTERNAL / "failed.log"  # the whole output of the last command that failed
ANSI = re.compile(r"\x1b\[[0-9;]*m")
ASSEMBLIES = INTERNAL / "assembly"

ENV = dict(os.environ, TEXINPUTS=":".join(
    [".", f"{ROOT}/content//", f"{ROOT}/data//", f"{ROOT}/tools/render/templates//",
     f"{ROOT}/render/ocots-style/latex//",
     f"{ROOT}/template/tex//", f"{ROOT}/template/assets//", ""]))


# The style sheets of this repository only (render/*.scss, often none), loaded after the shared
# style. Every page depends on them, `serve` watches them and the style linter checks them: a new
# sheet needs only its place in a theme. A style that two documents need goes into design-tokens.
LOCAL_STYLES = sorted(p.relative_to(ROOT).as_posix() for p in RENDER.glob("*.scss"))

# What this command says; main() gives it the language of the document.
REPORT = report.Report()


def tr(text: str, **values) -> str:
    return REPORT.tr(text, **values)


class BuildError(Exception):
    pass


# ---------------------------------------------------------------- languages

def course_languages() -> tuple[str, list[str]]:
    """The language of the course and its translations (content/metadata.toml)."""
    meta = tomllib.loads((ROOT / "content/metadata.toml").read_text())
    return meta.get("language", "en"), meta.get("translations", [])


def build_languages(only: str | None = None) -> list[str | None]:
    """The languages to build, the translations first: the original language comes last,
    so that the generated pages of render/ are its own at the end. None is the original
    language."""
    original, translations = course_languages()
    if only and only != original and only not in translations:
        raise BuildError(f"--lang {only}: not a language of content/metadata.toml "
                         f"({', '.join([original, *translations])})")
    if only:
        return [None if only == original else only]
    return [*translations, None]


def language_code(language: str | None) -> str:
    """The code of a language: None is the language of the course."""
    original, _ = course_languages()
    return original if language is None else language


def out_dir(language: str | None) -> Path:
    """Where the documents of a language go: out/<code>/, the course's language included."""
    return OUT / language_code(language)


def pdf_dir(language: str | None) -> Path:
    return out_dir(language) / "pdf"


def tp_dir(language: str | None) -> Path:
    return out_dir(language) / "tp"


def assembly_dir(edition: str, language: str | None) -> Path:
    """The assembly of one edition in one language: internal, never an artifact."""
    return ASSEMBLIES / edition / language_code(language)


def build_settings() -> settings.Settings:
    """The steps and checks of this repository (build.toml)."""
    try:
        return settings.load(ROOT)
    except settings.SettingsError as e:
        raise BuildError(str(e)) from e


def say(msg: str):
    console.info(msg)


def step(msg: str):
    console.step(msg)


def say_ok(msg: str):
    console.ok(msg)


def show_failure(output: str, tail: int = 25) -> None:
    """The end of the output of a command that failed, `tail` lines; when that cuts it, the
    whole output is kept in a file, so that nobody has to run the command again to read it."""
    lines = output.rstrip().splitlines()
    if not lines:
        return
    plain = [ANSI.sub("", line) for line in lines]
    if not console.enabled(sys.stderr):  # Quarto colours its errors even in a file
        lines = plain
    console.rule(stream=sys.stderr)
    console.muted("\n".join(lines[-tail:]), stream=sys.stderr)
    console.rule(stream=sys.stderr)
    if len(lines) > tail:
        FAILURE_LOG.parent.mkdir(parents=True, exist_ok=True)
        FAILURE_LOG.write_text("\n".join(plain) + "\n")
        console.muted(f"the last {tail} lines of {len(lines)}; all of them: "
                      f"{FAILURE_LOG.relative_to(ROOT)}", stream=sys.stderr)


def run(cmd: list[str], cwd: Path = ROOT, quiet: bool = True, env: dict | None = None,
        tail: int = 25) -> None:
    """Run a command; on failure, show the end of its output (show_failure) and stop. Quarto is
    run again when it crashes (assembler/quarto.py)."""
    def once() -> subprocess.CompletedProcess:
        return subprocess.run(cmd, cwd=cwd, env={**ENV, **(env or {})}, text=True,
                              stdout=subprocess.PIPE if quiet else None,
                              stderr=subprocess.STDOUT if quiet else None, check=False)
    r = quarto.again(once, console.warning) if cmd[0] == "quarto" else once()
    _check(cmd, r, tail)


def _check(cmd: list[str], r: subprocess.CompletedProcess, tail: int = 25) -> None:
    if r.returncode != 0:
        console.end_progress()
        if r.stdout:
            show_failure(r.stdout, tail)
        raise BuildError(f"failed: {' '.join(cmd)}")


def run_together(cmds: list[list[str]], done: Callable[[int], None]) -> None:
    """Run commands that do not depend on each other, as many at a time as the computer has
    cores. `done(i)` is called for each one, in their order. The first failure stops: it is the
    only one shown, and the commands not started yet are not run."""
    def once(cmd: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(cmd, cwd=ROOT, env=ENV, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, check=False)
    with ThreadPoolExecutor(os.cpu_count() or 1) as pool:
        for i, r in enumerate(pool.map(once, cmds)):
            if r.returncode != 0:
                pool.shutdown(wait=False, cancel_futures=True)
            _check(cmds[i], r)
            done(i)


def run_detail(cmd: list[str]) -> None:
    """Run a tool whose output matters only when it fails, and then more of it than of the
    others: it lists what to correct; --verbose shows it."""
    run(cmd, quiet=not REPORT.verbose, tail=60)


def files_under(rel: str) -> list[Path]:
    p = ROOT / rel
    if p.is_file():
        return [p]
    if p.is_dir():
        return sorted(f for f in p.rglob("*") if f.is_file() and f.name != ".DS_Store"
                      and not {"__pycache__", ".lake"} & set(f.parts))
    return []


def documents(edition: str, language: str | None) -> list[dict]:
    """The documents of one assembly (out/internal/assembly/<edition>/<language>/)."""
    return json.loads((assembly_dir(edition, language) / "documents.json").read_text())


def fingerprint(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(str(p.relative_to(ROOT)).encode())
        h.update(p.read_bytes() if p.exists() else b"<missing>")
    return h.hexdigest()
