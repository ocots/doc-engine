"""The build tool: one entry point for everything that is built, checked or served.

Run ./build (or ./build help) for the list of commands, ./build help <command> for the
details of one; the text is HELP below.
"""

from __future__ import annotations

import argparse
import errno
import hashlib
import http.server
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

import console
import report
import search_index
import settings
from assembler import quarto  # search_index puts the assembler on the path

ENGINE = Path(__file__).resolve().parent
ROOT = ENGINE.parent
RENDER = ROOT / "render"
OUT = ROOT / "out"
INTERNAL = OUT / "internal"
FAILURE_LOG = INTERNAL / "failed.log"  # the whole output of the last command that failed
ANSI = re.compile(r"\x1b\[[0-9;]*m")
ASSEMBLIES = INTERNAL / "assembly"
LEAN = ROOT / "lean"
LEAN_STATUS = INTERNAL / "lean" / "status.json"
# The compiled packages of Lean (Mathlib: 7 GB) are shared by every checkout and worktree
# whose lake-manifest.json asks for the same versions: lean/.lake/packages is a link to a
# folder of this store. OCOTS_LEAN_STORE overrides the place.
LEAN_STORE = Path(os.environ.get("OCOTS_LEAN_STORE", "~/.cache/ocots/lean")).expanduser()
# The virtual environments of the practical works in Python (#123), one per Python and set of
# requirements, shared like the Lean packages. OCOTS_PYTHON_STORE overrides the place.
PYTHON_STORE = Path(os.environ.get("OCOTS_PYTHON_STORE", "~/.cache/ocots/python")).expanduser()
# what Quarto's Jupyter engine needs, in every environment (besides requirements.txt)
PYTHON_BASE = ["jupyter", "ipykernel"]

ENV = dict(os.environ, TEXINPUTS=":".join(
    [".", f"{ROOT}/content//", f"{ROOT}/data//", f"{ROOT}/tools/render/templates//",
     f"{ROOT}/render/ocots-style/latex//",
     f"{ROOT}/template/tex//", f"{ROOT}/template/assets//", ""]))


def stop_stale_julia_server() -> None:
    """Quarto's Julia server (QuartoNotebookRunner) outlives the builds, one per machine, in
    the folder of the build that started it. Once that folder is gone (a removed worktree),
    every notebook fails ("`startpath` must be non-empty"): stop it, Quarto starts another."""
    r = subprocess.run(["pgrep", "-f", "quarto/julia"], capture_output=True, text=True, check=False)
    for pid in r.stdout.split():
        proc = Path(f"/proc/{pid}/cwd")
        if proc.exists():  # Linux
            cwd = os.readlink(proc)
        else:  # macOS
            out = subprocess.run(["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"],
                                 capture_output=True, text=True, check=False).stdout
            cwd = next((l[1:] for l in out.splitlines() if l.startswith("n")), "")
        if cwd and (cwd.endswith(" (deleted)") or not Path(cwd).exists()):
            subprocess.run(["kill", pid], check=False)
            say(tr("stopped Quarto's Julia server, started in {path} (removed)", path=cwd))


def quarto_julia() -> None:
    """The Julia of Quarto's engine (QUARTO_JULIA), for the practical works.

    Quarto 1.6 runs its notebooks with a QuartoNotebookRunner that does not load on Julia
    1.12 or later: the version is content/metadata.toml's `julia` (a juliaup channel, such
    as "1.10.11"), unless QUARTO_JULIA is already set.
    """
    stop_stale_julia_server()
    if "QUARTO_JULIA" in ENV:
        return
    meta = tomllib.loads((ROOT / "content/metadata.toml").read_text())
    channel = meta.get("julia")
    if not channel or shutil.which("julia") is None:
        return
    r = subprocess.run(["julia", f"+{channel}", "-e", "print(Sys.BINDIR)"],
                       capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise BuildError(f"Julia {channel} (content/metadata.toml) is not installed: "
                         f"juliaup add {channel}")
    ENV["QUARTO_JULIA"] = str(Path(r.stdout.strip()) / "julia")


# The style sheets of this course, written on their own and loaded after the shared style
# (render/*.scss, to move into ocots-style once settled). Every page depends on them, `serve`
# watches them and the style linter checks them: a new sheet needs only its place in a theme.
LOCAL_STYLES = sorted(p.relative_to(ROOT).as_posix() for p in RENDER.glob("*.scss"))
# Inputs of every page of a site (besides its own page and the content it includes).
GLOBAL_INPUTS = ["render/_quarto.yml", *LOCAL_STYLES,
                 "render/_quarto-generated.yml", "render/_quarto-review.yml",
                 "tools/render", "render/ocots-style", "render/assets",
                 "content/macros.tex", "content/references.bib"]
# What `serve` watches.
WATCHED = ["build.toml", "content", "views", "tools/views", "data", "code/experiments", "render/_quarto.yml", "render/_slides.yml",
           *LOCAL_STYLES,
           "render/_quarto-review.yml", "tools/render", "render/ocots-style", "render/style.toml",
           "render/assets", "tools/assembler", "tools/tikz2svg.sh", "tools/lean", "lean",
           "conventions"]


@dataclass(frozen=True)
class Site:
    """A built site: the public one (as published) or the review build, in a language.

    The site of a translation is rendered in its own folder, then copied into <code>/ of
    the site of the original language: one site, whose pages link to each other's language.
    """
    review: bool
    language: str | None = None   # None: the language of the course

    @property
    def name(self) -> str:
        return ("review" if self.review else "site") + (f"-{self.language}" if self.language else "")

    @property
    def edition(self) -> str:
        return "dev" if self.review else "public"

    @property
    def profile(self) -> str:  # Quarto profiles
        return "generated,review" if self.review else "generated"

    @property
    def folder(self) -> str:  # in render/
        return "_" + self.name

    @property
    def output(self) -> Path:
        return RENDER / self.folder

    @property
    def home(self) -> Path:
        """Where the pages are seen: the site of the original language, <code>/ for a translation."""
        root = RENDER / ("_review" if self.review else "_site")
        return root / self.language if self.language else root

    @property
    def language_code(self) -> str:
        """The code of this site's language (None means the language of the course)."""
        return language_code(self.language)

    @property
    def state(self) -> Path:
        kind = "review" if self.review else "site"
        return INTERNAL / "cache" / kind / f"{self.language_code}.json"


# Where Quarto writes the PDFs and notebooks, before ./build copies them into out/.
SCRATCH = "_build"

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
    if r.returncode != 0:
        console.end_progress()
        if quiet and r.stdout:
            show_failure(r.stdout, tail)
        raise BuildError(f"failed: {' '.join(cmd)}")


def run_detail(cmd: list[str]) -> None:
    """Run a tool whose output matters only when it fails, and then more of it than of the
    others: it lists what to correct; --verbose shows it."""
    run(cmd, quiet=not REPORT.verbose, tail=60)


# ---------------------------------------------------------------- steps

STYLE = RENDER / "ocots-style"
# the tokens of this publication only, overriding some of ocots-style's (optional)
STYLE_TOKENS = RENDER / "style.toml"
# the model of the site chosen by the author (content/metadata.toml: model), written as
# tokens for ocots-style ([style] model), after style.toml
STYLE_MODEL = RENDER / "_build/model.toml"
# the files of this repository that the style linter checks (besides ocots-style's own)
STYLE_LINT = ["--web", "render/*.scss",
              "--web", "render/assets/*.html", "--web", "render/assets/*.js",
              "--web", "tools/render/assets/*.html",
              "--web", "tools/render/filters/*.lua", "--web", "content/figures/*.ojs",
              "--tex", "content/figures/*.tex"]
# tools/render/templates/poly.latex is not linted: the linter of design-tokens v0.2.0 takes the
# class ocots-book for a colour (it knows only ocots-paper); see docs/pilote.md.


def theme() -> None:
    """The style (submodule ocots-style): generate the Sass and LaTeX colours of the tokens,
    lint the styles, write the style guide page of the review build."""
    if not (STYLE / "bin/ocots-style").exists():
        raise BuildError("render/ocots-style is missing: git submodule update --init")
    own = style_tokens(tomllib.loads((ROOT / "content/metadata.toml").read_text()))
    cmd = [sys.executable, str(STYLE / "bin/ocots-style")]
    run_detail(cmd + ["build", *own])
    run_detail(cmd + ["lint", *own, "--root", str(ROOT), *STYLE_LINT])
    run_detail(cmd + ["styleguide", *own, "render/style.qmd", "--note",
                      "This page is in the review build only."])


def style_tokens(meta: dict) -> list[str]:
    """The arguments --tokens of ocots-style: render/style.toml when there is one, then the
    model of the site of metadata.toml (`model`: poly, docs, sobre; without it, the default
    of ocots-style), checked by ocots-style against its models (revue de style, lot 4)."""
    own = [STYLE_TOKENS] if STYLE_TOKENS.exists() else []
    model = meta.get("model")
    if model is not None:
        if not isinstance(model, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", model):
            raise BuildError(f"content/metadata.toml: model = {model!r} is not the name of a model "
                             "(poly, docs, sobre)")
        STYLE_MODEL.parent.mkdir(parents=True, exist_ok=True)
        STYLE_MODEL.write_text("# generated by tools/build.py from content/metadata.toml\n"
                               f'[style]\nmodel = "{model}"\n')
        own.append(STYLE_MODEL)
    return [arg for path in own for arg in ("--tokens", str(path))]


_themed = False


def assemble(edition: str, language: str | None = None, output: str = SCRATCH,
             review: bool = False) -> Path:
    """Assemble an edition in a language; Quarto will write into render/<output>."""
    global _themed
    if not _themed:  # once per command: the style does not depend on the edition
        theme()
        _themed = True
    lean_status()
    assembly = assembly_dir(edition, language)
    messages = INTERNAL / "messages.json"  # its warnings, given once at the end of the build
    messages.parent.mkdir(parents=True, exist_ok=True)
    messages.unlink(missing_ok=True)
    r = subprocess.run([sys.executable, "tools/assembler/assemble.py", "--edition", edition,
                        "--messages", str(messages),
                        *(["--language", language] if language else []),
                        "--assembly-dir", str(assembly),
                        "--output-dir", output, *(["--review"] if review else [])],
                       cwd=ROOT, check=False)
    if messages.exists():
        said = json.loads(messages.read_text())
        REPORT.warn(said["warnings"])
        if said["summary"]:
            REPORT.detail(said["summary"])
    if r.returncode != 0:
        raise BuildError("the assembler stopped (see the errors above)")
    return assembly


def files_under(rel: str) -> list[Path]:
    p = ROOT / rel
    if p.is_file():
        return [p]
    if p.is_dir():
        return sorted(f for f in p.rglob("*") if f.is_file() and f.name != ".DS_Store"
                      and not {"__pycache__", ".lake"} & set(f.parts))
    return []


def lean_sources() -> list[Path]:
    return [*files_under("tools/lean"),
            *(f for f in files_under("lean") if f.suffix == ".lean"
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


def prune(days: int = 60, dry_run: bool = False) -> None:
    """Remove the folders of the stores (Lean packages, Python environments) not used for
    DAYS days (a later build creates or downloads them again)."""
    for none, store in ((tr("no shared Lean packages"), LEAN_STORE),
                        (tr("no shared Python environments"), PYTHON_STORE)):
        if not store.exists():
            say(none)
            continue
        for d in sorted(store.iterdir()):
            used = d / ".used"
            age = (time.time() - (used.stat().st_mtime if used.exists()
                                  else d.stat().st_mtime)) / 86400
            size = sum(f.stat().st_size for f in d.rglob("*")
                       if f.is_file() and not f.is_symlink()) / 2**30
            old = age > days
            say(tr("{name}  {size} GB, unused for {days} days", name=d.name, size=f"{size:.2f}",
                   days=f"{age:.0f}")
                + (f" -> {tr('would be removed') if dry_run else tr('removed')}" if old else ""))
            if old and not dry_run:
                shutil.rmtree(d)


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
    if not build_settings().lean:
        if force:
            say(tr("Lean: off in build.toml ([steps] lean)"))
        return
    share_lean_packages()
    fp = fingerprint(lean_sources())
    if not force and LEAN_STATUS.exists() and json.loads(LEAN_STATUS.read_text()).get("fingerprint") == fp:
        return
    if shutil.which("lake") is None:
        raise BuildError("lake is not installed (Lean, through elan): see lean/README.md")
    t = time.time()
    manifest = json.loads((LEAN / "lake-manifest.json").read_text())
    needs_mathlib = any(p["name"] == "mathlib" for p in manifest["packages"])
    if needs_mathlib and not (LEAN / ".lake/packages/mathlib/.lake/build").exists():
        step(tr("Lean: downloading the compiled Mathlib (once)"))
        run(["lake", "exe", "cache", "get"], cwd=LEAN, quiet=False)
    with REPORT.working(tr("Lean: checking the library…")):
        run(["lake", "build"], cwd=LEAN)
    lakefile = tomllib.loads((LEAN / "lakefile.toml").read_text())
    roots = [r for lib in lakefile.get("lean_lib", [])
             for r in lib.get("roots", [lib["name"]])]
    query = (ROOT / "tools/lean/query.lean").read_text()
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
        show_failure(r.stdout + r.stderr)
        raise BuildError("the Lean status query failed")
    decls = {}
    for line in r.stdout.splitlines():
        if line.startswith("OCOTS-LEAN "):
            d = json.loads(line.removeprefix("OCOTS-LEAN "))
            name = d.pop("name")
            d["file"] = "lean/" + d["module"].replace(".", "/") + ".lean"
            lines = (ROOT / d["file"]).read_text().splitlines()
            value = d.pop("value")  # of a definition, the value is part of what it says
            d |= source_of(lines, d["first"], d["last"], value if d["kind"] == "theorem" else None)
            decls[name] = d
    mathlib = next((p.get("inputRev") or p["rev"] for p in manifest["packages"]
                    if p["name"] == "mathlib"), "")
    LEAN_STATUS.write_text(json.dumps({
        "fingerprint": fp, "toolchain": (LEAN / "lean-toolchain").read_text().strip(),
        "mathlib": mathlib, "declarations": decls}, indent=1, ensure_ascii=False))
    REPORT.result(tr("Lean: {n} declarations checked", n=len(decls)), time.time() - t)
    REPORT.detail(str(LEAN_STATUS.relative_to(ROOT)))


# Les figures du site sont agrandies d'autant (tools/tikz2svg.sh) : leur texte garde, relativement
# au texte de la page, la taille qu'il a dans le PDF.
FIGURE_SCALE = 1.25
TOKENS = RENDER / "ocots-style/tokens.toml"


def figure_width(tokens: Path) -> str:
    """La largeur à laquelle compiler les figures du site : la colonne du texte (content-width
    des tokens, en px CSS de 1/96 in), divisée par l'agrandissement des figures."""
    width = tomllib.loads(tokens.read_text())["sizes"]["content-width"]
    m = re.fullmatch(r"(\d+(?:\.\d+)?)px", width)
    if not m:
        raise ValueError(f"{tokens}: content-width {width!r} n'est pas en px")
    return f"{float(m.group(1)) / 96 * 2.54 / FIGURE_SCALE:.2f}cm"


def figures() -> None:
    """SVG of the pgfplots figures for the sites, and the data for the interactive ones."""
    if not (ROOT / "content/figures").exists():
        return
    shared = [ROOT / "content/macros.tex", ROOT / "tools/tikz2svg.sh", TOKENS,
              ROOT / "render/ocots-style/latex/ocots-tokens.tex", *files_under("data")]
    newest_shared = max(f.stat().st_mtime for f in shared if f.exists())
    out = RENDER / "generated"
    out.mkdir(parents=True, exist_ok=True)
    width = figure_width(TOKENS)
    for tex in sorted((ROOT / "content/figures").glob("*.tex")):
        svg = out / f"{tex.stem}.svg"
        if not svg.exists() or svg.stat().st_mtime < max(tex.stat().st_mtime, newest_shared):
            with console.progress(tr("figure {name}", name=tex.stem)):
                run(["tools/tikz2svg.sh", str(tex), str(svg), width, str(FIGURE_SCALE)])
            REPORT.result(tr("figure {name}", name=tex.stem))
    (out / "data").mkdir(parents=True, exist_ok=True)
    for csv in (ROOT / "data").glob("*.csv"):
        target = out / "data" / csv.name
        if not target.exists() or target.read_bytes() != csv.read_bytes():
            shutil.copyfile(csv, target)


def part(title: str, language: str | None) -> None:
    """Say what is built now, with its language when the document has several."""
    several = len(build_languages()) > 1
    REPORT.part(title, language_code(language) if several else None)


def documents(edition: str, language: str | None) -> list[dict]:
    """The documents of one assembly (out/internal/assembly/<edition>/<language>/)."""
    return json.loads((assembly_dir(edition, language) / "documents.json").read_text())


def build_pdf(drafts: bool = False, language: str | None = None) -> Path:
    """Every PDF of the edition: the poly, and the statement (and solutions) of each tutorial.

    In the public edition (the students'), the solutions of a tutorial are built only when
    published (content/structure.toml). The drafts edition writes <name>-drafts.pdf.
    """
    edition = "dev" if drafts else "public"
    part("PDF, teachers' edition" if drafts else "PDF", language)
    assembly = assemble(edition, language)
    out = pdf_dir(language)
    out.mkdir(parents=True, exist_ok=True)
    docs = documents(edition, language)
    first = None
    pdfs = [doc for doc in docs if doc.get("format") != "ipynb"]  # the notebooks: ./build tp
    for i, doc in enumerate(pdfs):
        t = time.time()
        name = doc["name"]
        target = out / (f"{name}-drafts.pdf" if drafts else f"{name}.pdf")
        with console.progress(target.name, len(pdfs)) as update:
            update(target.name, i)
            run(["quarto", "render", f"{name}.qmd", "--to", "pdf"], cwd=RENDER)
        rendered = RENDER / SCRATCH / f"{name}.pdf"
        shutil.copyfile(rendered, target)
        rendered.unlink()  # the sites get the PDFs of their own edition (build_site)
        run_detail([sys.executable, "tools/check_numbering.py", f"render/{name}.aux",
                    str(assembly / "numbering.json"), *doc["files"]])
        REPORT.result(target.name, time.time() - t)
        shutil.copyfile(RENDER / f"{name}.aux", assembly / f"{name}.aux")
        first = first or target
    return first


def julia_projects(edition: str, language: str | None) -> list[Path]:
    """The folders of the practical works of one assembly that have Julia (#47: a
    practical work declares its programming languages; a Python-only one has no project)."""
    return sorted({ROOT / "content" / d["folder"]
                   for d in documents(edition, language)
                   if d.get("folder") and d.get("proglang", "julia") == "julia"})


def python_requirements(folder: Path) -> list[str]:
    """The lines of the requirements.txt of a practical work, without comments, blank lines
    and spaces around (none when it has no such file)."""
    f = folder / "requirements.txt"
    lines = (l.split("#", 1)[0].strip() for l in f.read_text().splitlines()) if f.exists() else ()
    return [l for l in lines if l]


def python_env_key(requirements: list[str], python: str) -> str:
    """The key of an environment: the same Python (version) and the same requirements give
    the same key, a line more or less another one."""
    return hashlib.sha1(json.dumps([python, PYTHON_BASE, requirements]).encode()).hexdigest()[:12]


def python_version(python: str) -> str:
    r = subprocess.run([python, "-c", "import sys; print(*sys.version_info[:3], sep='.')"],
                       capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise BuildError(f"python: cannot run {python}")
    return r.stdout.strip()


# A practical work with a pyproject.toml has the exact versions of its packages, indirect ones
# included, in uv.lock (#125), as Manifest.toml does for Julia. Its environment is made from
# the lock by uv; a requirements.txt alone is still accepted (above).
PYTHON_LOCK = ("pyproject.toml", "uv.lock")
# the environment files of each language, that the archives of the other one do not hold
PYTHON_FILES = {*PYTHON_LOCK, "requirements.txt"}
JULIA_FILES = {"Project.toml", "Manifest.toml"}
_checked_locks: set[Path] = set()  # checked once per run


def python_locked(folder: Path) -> bool:
    """Whether a practical work locks its packages; two sources of them are refused."""
    if not (folder / "pyproject.toml").exists():
        return False
    if (folder / "requirements.txt").exists():
        raise BuildError(f"{folder.relative_to(ROOT)}: pyproject.toml and requirements.txt: keep "
                         "pyproject.toml (the archive gets a requirements.txt made from uv.lock)")
    return True


def need_uv(folder: Path) -> None:
    """No fallback without uv: pip would not install the versions of the lock."""
    if shutil.which("uv") is None:
        raise BuildError(f"{folder.relative_to(ROOT)} has a uv.lock and uv is not installed: "
                         "curl -LsSf https://astral.sh/uv/install.sh | sh (or: brew install uv)")


def check_python_lock(folder: Path) -> None:
    """The lock exists, follows pyproject.toml, and has what Quarto needs."""
    if folder in _checked_locks:
        return
    need_uv(folder)
    where = folder.relative_to(ROOT)
    lock = folder / "uv.lock"
    if not lock.exists():
        raise BuildError(f"{where}: no uv.lock: ./build lock")
    try:
        run(["uv", "lock", "--check", "-q", "--project", str(folder)])
    except BuildError as e:
        raise BuildError(f"{where}: uv.lock does not follow pyproject.toml (or uv cannot check "
                         f"it, see above): ./build lock ({e})") from e
    names = {p["name"] for p in tomllib.loads(lock.read_text()).get("package", [])}
    missing = [p for p in PYTHON_BASE if p not in names]
    if missing:
        raise BuildError(f"{where}: pyproject.toml has no {', '.join(missing)}, which Quarto needs: "
                         f"uv add --dev --project {where} {' '.join(missing)}")
    _checked_locks.add(folder)


def lock_python(upgrade: bool = False) -> None:
    """./build lock: write the uv.lock of every practical work that has a pyproject.toml. The
    versions already locked stay, unless --upgrade."""
    folders = [f.parent for f in sorted((ROOT / "content").rglob("pyproject.toml"))
               if ".venv" not in f.parts]
    if not folders:
        say(tr("no practical work with a pyproject.toml"))
    for folder in folders:
        need_uv(folder)
        run(["uv", "lock", "-q", *(["--upgrade"] if upgrade else []), "--project", str(folder)])
        REPORT.result(str((folder / "uv.lock").relative_to(ROOT)))


def export_requirements(folder: Path, target: Path) -> None:
    """The requirements.txt of the archive, for those who do not have uv: the versions of the
    lock, without the tools of the author (the group dev: Jupyter)."""
    r = subprocess.run(["uv", "export", "-q", "--frozen", "--no-dev", "--no-emit-project",
                        "--no-hashes", "--no-annotate", "--no-header", "--project", str(folder)],
                       env=ENV, capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise BuildError(f"{folder.relative_to(ROOT)}: uv export failed: {r.stderr.strip()}")
    target.write_text("# Généré depuis uv.lock : ne pas modifier.\n" + r.stdout)


def python_env(folder: Path) -> str:
    """The Python of the environment of a practical work (Jupyter, ipykernel and its
    requirements.txt), created in the store on the first use and shared afterwards.

    Nothing is installed in the Python of the machine (it may be managed by the system,
    PEP 668). With a uv.lock, uv installs exactly its versions; otherwise the tool is uv
    when it is there, `python -m venv` if not. The folder's
    .used is touched at every build: `./build prune` removes what is not used any more.
    """
    base = ENV.get("OCOTS_PYTHON", ENV.get("QUARTO_PYTHON", sys.executable))
    locked = python_locked(folder)
    if locked:
        check_python_lock(folder)
        requirements = ["uv.lock", (folder / "uv.lock").read_text()]
    else:
        requirements = python_requirements(folder)
    env = PYTHON_STORE / python_env_key(requirements, python_version(base))
    python = env / "bin" / "python"
    if not (env / ".ready").exists():
        shutil.rmtree(env, ignore_errors=True)  # an installation that did not end
        env.parent.mkdir(parents=True, exist_ok=True)
        packages = [f"{folder.relative_to(ROOT)}/uv.lock"] if locked \
            else [*PYTHON_BASE, *requirements]
        REPORT.note(tr("Python: creating the environment {name} ({packages})", name=env.name,
                       packages=", ".join(packages)))
        reqfile = folder / "requirements.txt"
        try:
            if locked:
                run(["uv", "sync", "-q", "--frozen", "--no-install-project", "--python", base,
                     "--project", str(folder)], env={"UV_PROJECT_ENVIRONMENT": str(env)})
            elif shutil.which("uv"):
                run(["uv", "venv", "-q", "--python", base, str(env)])
                run(["uv", "pip", "install", "-q", "--python", str(python), *PYTHON_BASE,
                     *(["-r", str(reqfile)] if requirements else [])])
            else:
                run([base, "-m", "venv", str(env)])
                run([str(python), "-m", "pip", "install", "-q", *PYTHON_BASE,
                     *(["-r", str(reqfile)] if requirements else [])])
        except BuildError as e:
            shutil.rmtree(env, ignore_errors=True)
            raise BuildError(f"python: the environment of {folder.relative_to(ROOT)} cannot be "
                             f"created, check its {'uv.lock' if locked else 'requirements.txt'} "
                             f"({e})") from e
        (env / ".ready").write_text("\n".join(packages) + "\n")
    (env / ".used").touch()
    return str(python)


def python_docs(edition: str, language: str | None) -> list[dict]:
    """The documents of one assembly that are practical works in Python."""
    return [d for d in documents(edition, language)
            if d.get("folder") and d.get("proglang") == "python"]


def quarto_env(doc: dict | None) -> dict:
    """The environment of Quarto for one document: QUARTO_PYTHON is the environment of its
    practical work when it is in Python (#123)."""
    if doc and doc.get("folder") and doc.get("proglang") == "python":
        return {"QUARTO_PYTHON": python_env(ROOT / "content" / doc["folder"])}
    return {}


def page_doc(page: str, docs: list[dict]) -> dict | None:
    """The document of a page of a practical work (tp-1-python.qmd: the notebook tp-1-python)."""
    return next((d for d in docs if d.get("notebook") == page.removesuffix(".qmd")), None)


def instantiate(edition: str, language: str | None) -> None:
    """Install the packages of every practical work (its Project.toml for Julia, a virtual
    environment for Python), once."""
    quarto_julia()
    julia = ENV.get("QUARTO_JULIA", "julia")
    for folder in julia_projects(edition, language):
        if (folder / "Project.toml").exists():
            run([julia, f"--project={folder}", "-e", "using Pkg; Pkg.instantiate()"])
    for doc in python_docs(edition, language):
        python_env(ROOT / "content" / doc["folder"])


def check_notebook_math(notebook: Path) -> None:
    """A notebook must not use the macros of content/macros.tex: the KaTeX of VS Code and
    of JupyterLab does not know them (the filter writes them out)."""
    names = re.findall(r"command\*?\s*\{\\(\w+)\}", (ROOT / "content/macros.tex").read_text())
    if not names:
        return
    used = re.compile(r"\\(" + "|".join(names) + r")(?![A-Za-z])")
    cells = json.loads(notebook.read_text())["cells"]
    found = sorted({m for c in cells if c["cell_type"] == "markdown"
                    for m in used.findall("".join(c["source"]))})
    if found:
        shown = notebook.relative_to(ROOT) if notebook.is_relative_to(ROOT) else notebook
        raise BuildError(f"{shown}: macros left in the text "
                         f"({', '.join('\\' + f for f in found)}): KaTeX will not render them")


def build_tp(drafts: bool = False, language: str | None = None, assembled: bool = False) -> None:
    """The notebooks of the practical works, and their archives -> out/<language>/tp/.

    The students' edition has the notebook without the solutions; the teachers' edition
    (--drafts) has also the one with them (<tp>-corrige). An archive holds the notebook,
    the Project.toml (and Manifest.toml) of the practical work and its other files.
    `assembled`: build_pdf has just assembled this edition in this language (./build all).
    """
    edition = "dev" if drafts else "public"
    part("Notebooks, teachers' edition" if drafts else "Notebooks", language)
    if not assembled:
        assemble(edition, language)
    quarto_julia()
    out = tp_dir(language)
    out.mkdir(parents=True, exist_ok=True)
    for doc in documents(edition, language):
        if doc.get("format") != "ipynb":
            continue
        t = time.time()
        notebook = doc["notebook"]
        env = quarto_env(doc)  # may create the environment of its language, and say so
        with console.progress(notebook):
            run(["quarto", "render", f"{doc['name']}.qmd", "--to", "ipynb"], cwd=RENDER, env=env)
        rendered = RENDER / SCRATCH / f"{notebook}.ipynb"
        folder = out / notebook
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        shutil.copyfile(rendered, folder / f"{notebook}.ipynb")
        check_notebook_math(folder / f"{notebook}.ipynb")
        rendered.unlink()
        source = ROOT / "content" / doc["folder"]
        # the environment of the other languages is not in the archive (#47): the Julia
        # project for a Python notebook, the Python files for a Julia one
        python = doc.get("proglang") == "python"
        other = JULIA_FILES if python else PYTHON_FILES if doc.get("proglang") == "julia" else set()
        for f in sorted(source.rglob("*")):
            if (f.is_file() and f.suffix != ".qmd" and f.name not in other
                    and ".venv" not in f.relative_to(source).parts):
                target = folder / f.relative_to(source)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, target)
        if python and python_locked(source):
            export_requirements(source, folder / "requirements.txt")
        shutil.make_archive(str(out / notebook), "zip", out, notebook)
        REPORT.result(notebook, time.time() - t)


def site_pages(docs: list[dict]) -> list[str]:
    """The HTML pages, from the generated project file (the PDF excluded)."""
    text = (RENDER / "_quarto-generated.yml").read_text()
    block = text.split("render:", 1)[1].split("website:", 1)[0]
    pages = re.findall(r"^\s*-\s*(\S+\.qmd)\s*$", block, re.MULTILINE)
    pdfs = {f"{d['name']}.qmd" for d in docs}
    return [p for p in pages if p not in pdfs]


def page_inputs(page: str, bricks: dict, assembly: Path) -> list[Path]:
    wrapper = RENDER / page
    inputs = [wrapper]
    for inc in re.findall(r"\{\{< include (\S+) >\}\}", wrapper.read_text()):
        inputs.append(Path(os.path.normpath(RENDER / inc)))  # content/, or render/proglang/
    html = page.removesuffix(".qmd") + ".html"
    for b in bricks.values():  # the files shown in the code drawers of its figures
        fig = b.get("figure")
        if fig and (b.get("page") == html or page == "slides.qmd"):
            inputs += [ROOT / f for f in [fig["tex"], fig.get("ojs"), *fig["scripts"]] if f]
    for g in GLOBAL_INPUTS:
        inputs += files_under(g)
    # not the .aux that ./build pdf leaves there: the assembler reads them for "Lecture notes,
    # p. 7", which is in the wrapper; as inputs, they had every page rendered after ./build pdf
    inputs += sorted(f for f in assembly.rglob("*") if f.is_file() and f.suffix != ".aux")
    return inputs


def input_kind(rel: str, page: str) -> str:
    """What a file, relative to the repository, is for a page: said when the page is rendered
    again. The texts are messages of report.py."""
    if rel.startswith("tools/"):
        return "engine"
    if rel.startswith(("render/ocots-style/", "render/assets/")) or rel in LOCAL_STYLES:
        return "style"
    if rel in ("render/_quarto.yml", "render/_quarto-review.yml"):
        return "settings"
    if rel in (f"render/{page}", "render/_quarto-generated.yml") or rel.startswith("out/"):
        return "numbering, menu or references"  # what the assembler writes
    return "source"


def why(page: str, old: dict | str | None, new: dict) -> tuple[str, set[str]]:
    """Why a page is rendered again: a message, and the files that changed (hashes OLD and NEW)."""
    if old is None:
        return "never built", set()
    if isinstance(old, str):  # written by an engine that kept one hash for all its files
        return "engine", set()
    changed = {f for f in old.keys() | new.keys() if old.get(f) != new.get(f)}
    if not changed:
        return "page missing", set()
    kinds = {input_kind(f, page) for f in changed}
    # what the assembler writes changes because of a source or a setting: the cause is enough
    for kind in ("style", "engine", "settings", "source"):
        if kind in kinds:
            return kind, {f for f in changed if input_kind(f, page) == kind}
    return kinds.pop(), changed


def fingerprint(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(str(p.relative_to(ROOT)).encode())
        h.update(p.read_bytes() if p.exists() else b"<missing>")
    return h.hexdigest()


def fingerprints(paths: list[Path], known: dict[Path, str]) -> dict[str, str]:
    """The hash of each file, by its path in the repository; KNOWN keeps those already read (the
    pages have most of their inputs in common)."""
    for p in paths:
        if p not in known:
            known[p] = hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.exists() else "missing"
    return {p.relative_to(ROOT).as_posix(): known[p] for p in paths}


def reasons(todo: list[str], state: dict, prints: dict, full: bool) -> str:
    """Why these pages are rendered again, in one line; the file is named when it is the only one."""
    if full:
        return tr("asked by --full")
    causes: dict[str, set[str]] = {}
    for page in todo:
        kind, files = why(page, state.get(page), prints[page])
        generated = kind == "numbering, menu or references"  # nothing to open there
        causes.setdefault(kind, set()).update(set() if generated else files)
        for f in sorted(files):
            REPORT.detail(f"{page.removesuffix('.qmd')} <- {f}")
    names = {"never built": tr("never built"), "page missing": tr("page missing"),
             "engine": tr("engine changed"), "style": tr("style changed"),
             "settings": tr("settings changed"), "source": tr("source changed"),
             "numbering, menu or references": tr("numbering, menu or references changed")}
    return ", ".join(names[kind] + (f" ({next(iter(files))})" if len(files) == 1 else "")
                     for kind, files in causes.items())


def place_activities(home: Path, numbering: dict, language: str | None) -> None:
    """Give the site of a language its pages of activities: Quarto copies the whole folder into
    every site. `<name>.<code>.html` is the page of a translation: there it takes the place of
    `<name>.html`, so that an activity has the same address in every language, and it goes from the
    other sites. The site of a translation also loses the activities without a title in its
    language: they would lead back to a card that is not there."""
    folder = home / "activites"
    if not folder.is_dir():
        return
    shown = {a["name"] for a in numbering.get("activities", [])}
    if language:
        if not shown:
            shutil.rmtree(folder)
            return
        for name in shown:
            translated = folder / f"{name}.{language}.html"
            if translated.exists():
                translated.replace(folder / f"{name}.html")
        for page in folder.glob("*.html"):
            if page.stem not in shown:
                page.unlink()
    for code in course_languages()[1]:
        for page in folder.glob(f"*.{code}.html"):
            page.unlink()


def build_site(site: Site, full: bool = False, only: list[str] | None = None) -> int:
    """Render the pages of a site whose inputs changed (among `only`); return their number.
    A translation has its own site, copied into <code>/ of the site of the course's language."""
    language = site.language
    part("Review site" if site.review else "Public site", language)
    assembly = assemble(site.edition, language, site.folder, site.review)
    pdfs = pdf_dir(language)
    tps = tp_dir(language)
    figures()
    instantiate(site.edition, language)
    docs = documents(site.edition, language)
    pages = [p for p in site_pages(docs) if only is None or p in only]
    state = json.loads(site.state.read_text()) if site.state.exists() else {}
    bricks = json.loads((assembly / "numbering.json").read_text())["bricks"]
    t = time.time()
    known: dict[Path, str] = {}
    prints = {page: fingerprints(page_inputs(page, bricks, assembly), known) for page in pages}
    todo = [page for page in pages if full or state.get(page) != prints[page]
            or not (site.output / (page.removesuffix(".qmd") + ".html")).exists()]
    if todo:
        cause = reasons(todo, state, prints, full)
        if len(todo) == 1:
            REPORT.note(tr("{name} to render: {why}", name=todo[0].removesuffix(".qmd"), why=cause))
        else:
            REPORT.note(tr("{todo} of {total} pages to render: {why}", todo=len(todo),
                           total=len(pages), why=cause))
        with REPORT.working("", len(todo)) as update:
            for i, page in enumerate(todo):
                name = page.removesuffix(".qmd")
                update(name, i)
                started = time.time()
                run(["quarto", "render", page, "--profile", site.profile], cwd=RENDER,
                    env=quarto_env(page_doc(page, docs)))
                REPORT.detail(f"{name} ({time.time() - started:.0f} s)")
    state |= prints
    site.state.parent.mkdir(parents=True, exist_ok=True)
    site.state.write_text(json.dumps(state, indent=1))
    try:  # the numbered statements in the search index (tools/search_index.py)
        search_index.update(site.output, assembly)
    except ValueError as e:
        raise BuildError(str(e)) from e
    # The links "PDF" of the site: the PDFs of its edition, when they have been built (the
    # review build takes the drafts edition when there is one).
    pdf = None
    for doc in docs:
        names = [f"{doc['name']}-drafts.pdf", f"{doc['name']}.pdf"] \
            if site.edition == "dev" else [f"{doc['name']}.pdf"]
        if doc.get("format") == "ipynb":  # a notebook and its archive (./build tp)
            notebook = doc["notebook"]
            if (tps / f"{notebook}.zip").exists():
                shutil.copyfile(tps / notebook / f"{notebook}.ipynb",
                                site.output / f"{notebook}.ipynb")
                shutil.copyfile(tps / f"{notebook}.zip", site.output / f"{notebook}.zip")
            continue
        found = next((pdfs / n for n in names if (pdfs / n).exists()), None)
        if found:
            shutil.copyfile(found, site.output / f"{doc['name']}.pdf")
            pdf = pdf or found
    if len(todo) == 1:
        REPORT.result(tr("1 page rendered: {name}", name=todo[0].removesuffix(".qmd")),
                      time.time() - t)
    elif todo:
        REPORT.result(tr("{n} pages rendered", n=len(todo)), time.time() - t)
    elif not REPORT.compact:
        REPORT.result(tr("1 page, up to date") if len(pages) == 1
                      else tr("{total} pages, all up to date", total=len(pages)))
    if not pdf and not REPORT.compact:
        REPORT.note(tr("no PDF yet for its link: ./build pdf"))
    if language:  # the site of a translation: in <code>/ of the site
        shutil.rmtree(site.home, ignore_errors=True)
        shutil.copytree(site.output, site.home)
    place_activities(site.home, json.loads((assembly / "numbering.json").read_text()), language)
    if language:
        REPORT.detail(f"-> {site.home.relative_to(ROOT)}")
    return len(todo)


def build_sites(review: bool, language: str | None = None, full: bool = False,
                only: list[str] | None = None) -> int:
    """The site (or the review build) in every language, or in one (--lang)."""
    return sum(build_site(Site(review, lang), full, only) for lang in build_languages(language))


def open_file(path: Path) -> None:
    if not path.exists():
        raise BuildError(f"{path.relative_to(ROOT)} does not exist: build it first")
    if sys.platform == "darwin":
        skim = subprocess.run(["open", "-Ra", "Skim"], capture_output=True, check=False).returncode == 0
        cmd = ["open", "-a", "Skim", str(path)] if skim and path.suffix == ".pdf" \
            else ["open", str(path)]
    elif sys.platform.startswith("linux"):
        cmd = ["xdg-open", str(path)]
    else:
        os.startfile(path)  # type: ignore[attr-defined]  # Windows
        return
    subprocess.run(cmd, check=True)


def open_document(name: str, drafts: bool, language: str | None) -> None:
    """Open a built document: a PDF of out/<language>/pdf/ by its name, or the slides."""
    if language:  # a language of the course, or an error
        language = build_languages(language)[0]
    if name == "slides":
        return open_file(Site(False, language).home / "slides.html")
    if name == "transparents":  # the slides in PDF, in 16:9; transparents-4x3 for the other
        name = "transparents-16x9"
    folder = pdf_dir(language)
    path = folder / f"{name}{'-drafts' if drafts else ''}.pdf"
    if not path.exists():
        built = sorted(f.stem for f in folder.glob("*.pdf"))
        raise BuildError(f"{path.relative_to(ROOT)} does not exist (./build pdf"
                         f"{' --drafts' if drafts else ''}). Built: {', '.join(built) or 'none'}")
    open_file(path)


# ---------------------------------------------------------------- serve

RELOAD = """<script>
(function () {  // added by ./build serve: reload when the site has been rebuilt
  var seen = null;
  setInterval(function () {
    fetch("/__build/version").then(function (r) { return r.text(); }).then(function (v) {
      if (seen === null) seen = v; else if (v !== seen) location.reload();
    }).catch(function () {});
  }, 700);
})();
</script>"""


class Server:
    def __init__(self, root: Path, port: int):
        self.version = 0
        server = self

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=str(root), **kw)

            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/__build/version":
                    return self.reply(str(server.version).encode(), "text/plain")
                path = self.path.split("?", 1)[0].split("#", 1)[0]
                if path.endswith("/"):
                    path += "index.html"
                file = root / path.lstrip("/")
                if file.suffix == ".html" and file.is_file():
                    html = file.read_text(encoding="utf-8")
                    html = html.replace("</body>", RELOAD + "</body>", 1)
                    return self.reply(html.encode("utf-8"), "text/html; charset=utf-8")
                return super().do_GET()

            def reply(self, body: bytes, ctype: str):
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def end_headers(self):
                self.send_header("Cache-Control", "no-store")
                super().end_headers()

        self.httpd, self.port = self.bind(Handler, port)

    @staticmethod
    def bind(handler, port: int, tries: int = 20):
        """The server on PORT, or on the next free port: another ./build serve may still run."""
        for p in range(port, port + tries):
            try:
                return http.server.ThreadingHTTPServer(("127.0.0.1", p), handler), p
            except OSError as e:
                if e.errno not in (errno.EADDRINUSE, errno.EACCES):
                    raise
        raise BuildError(f"ports {port} to {port + tries - 1} are all in use: --port N")

    def start(self):
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()


def snapshot() -> dict[str, float]:
    return {str(f): f.stat().st_mtime for rel in WATCHED for f in files_under(rel)}


def open_url(url: str) -> None:
    if sys.platform == "darwin":
        subprocess.run(["open", url], check=False)
    elif sys.platform.startswith("linux"):
        subprocess.run(["xdg-open", url], check=False)
    else:
        os.startfile(url)  # type: ignore[attr-defined]  # Windows


# The servers started by ./build serve in this checkout: one file each, <which>.json.
SERVERS = INTERNAL / "serve"


def running_servers() -> dict[str, dict]:
    """The servers of this checkout still running, by name (review, site)."""
    found = {}
    for f in sorted(SERVERS.glob("*.json")) if SERVERS.exists() else []:
        info = json.loads(f.read_text())
        cmd = subprocess.run(["ps", "-p", str(info["pid"]), "-o", "command="],
                             capture_output=True, text=True, check=False).stdout
        if "serve" in cmd:
            found[f.stem] = info
        else:  # gone without cleaning up (a closed terminal)
            f.unlink()
    return found


def stop(only: str | None = None) -> list[int]:
    """Stop the servers of this checkout (./build serve) and free their ports."""
    ports = []
    for name, info in running_servers().items():
        if only and name != only:
            continue
        pid = info["pid"]
        os.kill(pid, signal.SIGINT)  # as Ctrl-C: it closes its port
        for _ in range(30):
            time.sleep(0.1)
            if subprocess.run(["ps", "-p", str(pid)], capture_output=True, check=False).returncode != 0:
                break
        else:
            os.kill(pid, signal.SIGTERM)
        (SERVERS / f"{name}.json").unlink(missing_ok=True)
        step(tr("./build serve {name} stopped (port {port} freed)", name=name, port=info["port"]))
        ports.append(info["port"])
    return ports


def serve(review: bool, port: int, open_browser: bool, language: str | None = None) -> None:
    """Serve a site at once (the port is taken before the build), build it in every
    language, then rebuild it on every change; the open pages reload."""
    which = "review" if review else "site"
    # the same server of this checkout, started earlier: replaced, its port reused
    for freed in stop(which):
        port = freed
    root = Site(review).home
    root.mkdir(parents=True, exist_ok=True)
    server = Server(root, port)
    server.start()
    SERVERS.mkdir(parents=True, exist_ok=True)
    pidfile = SERVERS / f"{which}.json"
    pidfile.write_text(json.dumps({"pid": os.getpid(), "port": server.port}))
    url = f"http://localhost:{server.port}/"
    what = tr("the review build") if review else tr("the site as published")
    if server.port != port:
        say(tr("port {port} is in use (another ./build serve still running?): "
               "port {other} instead", port=port, other=server.port))
    step(tr("{what} · {url} · Ctrl-C to stop", what=what, url=url))

    def now_is(text: str) -> str:
        return f"{time.strftime('%H:%M:%S')}  {text}"

    def rebuild() -> bool:
        try:
            build_sites(review, language)
            server.version += 1
            REPORT.give_warnings()
            console.ok("\n" + now_is("✓ " + tr("up to date ({time})", time=REPORT.duration(
                time.time() - REPORT.started))))
            return True
        except BuildError as e:
            REPORT.give_warnings(stopped=True)
            console.error(f"{e} ({tr('the browser shows the last good build')})")
            return False

    try:
        before = snapshot()  # before the build: a file saved while it runs is built next
        rebuild()
        REPORT.compact = True
        if open_browser:
            open_url(url)
        while True:
            time.sleep(0.5)
            now = snapshot()
            if now == before:
                continue
            time.sleep(0.3)  # let an editor finish writing
            now = snapshot()
            changed = sorted(set(now) ^ set(before) | {f for f in now if before.get(f) != now[f]})
            before = now
            shown = ", ".join(str(Path(f).relative_to(ROOT)) for f in changed[:3])
            step("\n" + now_is(tr("changed: {files}",
                                   files=shown + (" …" if len(changed) > 3 else ""))))
            REPORT.restart()
            rebuild()
    except KeyboardInterrupt:
        step("\n" + tr("Stopped"))
    finally:
        server.httpd.shutdown()
        server.httpd.server_close()
        if pidfile.exists() and json.loads(pidfile.read_text())["pid"] == os.getpid():
            pidfile.unlink()


# ---------------------------------------------------------------- other commands

def check_quarto() -> None:
    """The Quarto files of the repository load what they must: the filter and the scripts of the
    engine and of design-tokens, and each style sheet of the repository. A forgotten one gives no error in Quarto."""
    text = "\n".join(p.read_text() for p in (RENDER / "_quarto.yml", RENDER / "_slides.yml")
                     if p.exists())
    scripts = {p.name for p in (ENGINE / "render/assets").glob("*.html")}
    if "[[tp]]" not in (ROOT / "content/structure.toml").read_text():
        scripts -= {"tp-language.html"}  # the choice of the language of a practical work
    wanted = ["engine/filters/ocots.lua", *(f"engine/assets/{name}" for name in sorted(scripts)),
              *(p.name for p in sorted(RENDER.glob("*.scss"))),
              *(f"{STYLE.name}/assets/{p.name}" for p in sorted((STYLE / "assets").glob("*.html")))]
    missing = [name for name in wanted if name not in text]
    if missing:
        raise BuildError(f"render/_quarto.yml or _slides.yml does not load {', '.join(missing)}")


def test() -> None:
    """Check the repository. The tests of the engine and of the style are run by their own CI."""
    on = build_settings()
    REPORT.part("Checks")
    lean_status()  # its fingerprint covers every source: nothing to do again when it is the same
    check_quarto()
    if on.personal_data:
        run([sys.executable, "tools/donnees_personnelles.py"], quiet=False)
    if on.julia:
        run(["julia", "--project=.", "-e", "using Pkg; Pkg.test()"], cwd=ROOT / "code")
    for language in build_languages()[:-1]:  # the skeleton of every translation
        assemble("dev", language)
    assemble("dev")  # the links of the statements and the axioms of the Lean library
    done = [tr("style"), tr("every language assembled"), *([tr("personal data")] if on.personal_data else []),
            *(["Julia"] if on.julia else []), *(["Lean"] if on.lean else [])]
    REPORT.give_warnings()
    say_ok("\n✓ " + tr("All checks passed: {names}", names=", ".join(done)))



def data() -> None:
    if not build_settings().julia:
        say(tr("Julia is off in build.toml ([steps] julia)"))
        return
    exp = ROOT / "code/experiments"
    if not exp.exists():
        say(tr("no experiments (code/experiments)"))
        return
    run(["julia", "--project=.", "-e", "using Pkg; Pkg.instantiate()"], cwd=exp)
    for script in sorted(exp.glob("*.jl")):
        if script.name != "common.jl":
            step(tr("experiment: {name}", name=script.name))
            run(["julia", "--project=.", script.name], cwd=exp, quiet=False)


GENERATED = ["render/_quarto-generated.yml", "render/index.qmd", "render/poly.qmd", "render/slides.qmd", "render/style.qmd",
             "render/part-*.qmd", "render/sec-*.qmd", "render/chap-*.qmd", "render/td-*", "render/exam-*",
             "render/poly.*", "render/transparents*"]


def clean() -> None:
    stop()  # their state is in out/
    for d in [OUT, RENDER / ".quarto", RENDER / "generated", RENDER / "engine",
              RENDER / "site_libs",
              *RENDER.glob("_site*"), *RENDER.glob("_review*"), RENDER / SCRATCH]:
        shutil.rmtree(d, ignore_errors=True)
    for pattern in GENERATED:
        for f in ROOT.glob(pattern):
            if f.is_file():
                f.unlink()
    step(tr("out/, the built sites and the generated pages removed"))


# The commands: (group, name, summary, details). The help is written once, here.
COMMANDS = [
    ("See", "serve", "see the review build (or: serve site) in the browser, live",
     """./build serve          the review build: drafts, labels, variants, warnings
./build serve site     the site exactly as the students will see it

Builds the site in every language of the course (--lang: one only), serves it on
http://localhost:8000 (--port N; the next free port if it is taken), opens the browser
(--no-open: not), then rebuilds what changed at every save and reloads the open pages.
Each language has a link to the others at the top of every page. Stop with Ctrl-C."""),
    ("See", "stop", "stop the servers of ./build serve, and free their ports",
     """Stop every ./build serve of this checkout still running (one for the review build,
one for the site), as Ctrl-C would. A new ./build serve also replaces the one of the
same kind already running, on the same port: they do not pile up."""),
    ("See", "open", "open a built document: the poly (default), a TD, the slides",
     """./build open                  out/<language>/pdf/poly.pdf (in Skim when installed)
./build open td-1-corrige     any PDF of out/<language>/pdf/, by its name
./build open slides           the slides, in the browser
./build open transparents     the slides in PDF (beamer), 16:9; transparents-4x3: 4:3
--drafts: the teachers' edition (<name>-drafts.pdf); --lang en: a translation."""),
    ("Build", "pdf", "every PDF, students' edition: the poly, the tutorials, the slides",
     """Every PDF of the public edition, the students' one (published sections only):
out/<language>/pdf/poly.pdf, and for each tutorial out/<language>/pdf/td-N-enonce.pdf,
with td-N-corrige.pdf when its solutions are published (content/structure.toml), and the
slides of the chapters that have their own (beamer), in both formats from the same sources:
transparents-16x9.pdf and transparents-4x3.pdf. Every language has its folder, the
language of the course included.
--drafts: the teachers' edition, drafts and every solution -> <name>-drafts.pdf.
Every PDF build checks that the PDF prints the numbers computed by the assembler."""),
    ("Build", "tp", "the notebooks of the practical works and their archives",
     """The notebook of each practical work for the students (without solutions), with its
Project.toml and files, in out/<language>/tp/<tp>/ and out/<language>/tp/<tp>.zip.
--drafts: the teachers' edition, also the notebook with the solutions (<tp>-corrige).
The page of a practical work on the site is executed by ./build site; it shows the
solutions when they are published (content/structure.toml: solutions)."""),
    ("Build", "site", "the site as published, every language -> render/_site/",
     """The site as it will be published (public edition) -> render/_site/, a translation
in render/_site/<code>/, with the slides (slides.html). Only the pages whose inputs
changed are rendered again; --full renders every page. To look at it: ./build serve site."""),
    ("Build", "review", "the review build of the site, every language -> render/_review/",
     """The review build, never published (dev edition: drafts and every solution) ->
render/_review/, a translation in render/_review/<code>/. The pages of the site with,
around every brick, its label and number, what each view does with it, all its
variants, the omitted bricks and the warnings; and the page Style. To look at it and
have it rebuilt while writing: ./build serve."""),
    ("Build", "slides", "the slides only -> render/_site/slides.html",
     """The slides (reveal.js, the style of the site), public edition, in every language
(--lang: one) -> render/_site/slides.html. --open opens them in the browser."""),
    ("Build", "all", "everything: pdf, tp, site and review, every language",
     """pdf, tp, site, then review, in every language: everything that is published or
reviewed. The usual check before a pull request, with ./build test."""),
    ("Check", "test", "every check of this repository: style, personal data, translations",
     """The checks of this repository: its style sheets and Quarto files, its personal data, the
assembly of every language; and, when build.toml turns them on, the computations (Julia, code/)
and the Lean library (no sorry, standard axioms only). The tests of the engine and of the style
are run by the CI of their own repositories."""),
    ("Check", "lean", "check the Lean proofs -> out/internal/lean/status.json",
     """lake build, then the status of every declaration of the Lean library (module,
lines, axioms) -> out/internal/lean/status.json. Every build does it when lean/ changed;
this command forces it. Only when build.toml turns it on ([steps] lean)."""),
    ("Maintain", "lock", "lock the packages of the Python practical works -> uv.lock",
     """Writes the uv.lock of every practical work that has a pyproject.toml (content/tp/*/): the
exact versions of its packages, indirect ones included, for the students, the CI and this
machine. Run it after a change of pyproject.toml; a build stops when the lock does not follow
it. The versions already locked stay; --upgrade moves them to the latest allowed ones."""),
    ("Maintain", "clean", "remove everything that is built",
     """Remove out/, the built sites (render/_site*, render/_review*) and the generated
pages. The compiled Lean packages are not touched: see prune."""),
    ("Maintain", "data", "rerun the experiments of code/experiments (minutes)",
     """Rerun every script of code/experiments, which write data/ (CSV and their sidecar
TOML). A build never runs them: the data are versioned. Takes a few minutes."""),
    ("Maintain", "prune", "free the disk: remove the shared Lean packages and Python environments not used for a while",
     """The compiled Lean packages (Mathlib, 7 GB) are shared by every checkout and worktree
that asks for the same versions, in ~/.cache/ocots/lean (OCOTS_LEAN_STORE changes it); the
Python environments of the practical works, in ~/.cache/ocots/python (OCOTS_PYTHON_STORE).
Prune removes the versions that no build has used for --days days (60 by default), the old
ones left by a bump of Mathlib or a change of Python packages; a later build downloads or
creates them again if needed. --dry-run only lists them."""),
]

HELP_TAIL = """
Typical use:
  ./build serve            write, and watch the review build follow in the browser
  ./build serve site       the site exactly as the students will see it
  ./build open             the poly; ./build open td-1-corrige --drafts: a TD with solutions
  ./build all              build everything (before a pull request), then ./build test

The students' edition has only what content/structure.toml publishes; the teachers'
edition (--drafts, the review build) has the drafts and every solution.
./build help <command>     the details and options of a command
--verbose anywhere shows the details: the tools of the style, each page, each assembly
--no-color anywhere disables color (NO_COLOR=1 does the same)"""


def overview() -> str:
    width = max(len(name) for _, name, _, _ in COMMANDS)
    out = ["./build: builds, checks and shows the course from its sources (content/).",
           "", "Usage: ./build <command> [options]"]
    group = None
    for g, name, summary, _ in COMMANDS:
        if g != group:
            out += ["", f"{g}:"]
            group = g
        out.append(f"  {name:<{width}}  {summary}")
    return "\n".join(out) + "\n" + HELP_TAIL


def document_language() -> str:
    """The language of the messages: the document's; English when its metadata cannot be read
    (the command that needs them says why)."""
    try:
        return course_languages()[0]
    except (OSError, tomllib.TOMLDecodeError):
        return "en"


def results(what: str, only: str | None) -> list[tuple[str, str]]:
    """Where to find what a command built, or how to look at it."""
    if what in ("pdf", "tp"):
        folder = pdf_dir if what == "pdf" else tp_dir
        folders = [folder(language) for language in build_languages(only)]
        return [("PDF" if what == "pdf" else "Notebooks",
                 "  ".join(f"{f.relative_to(ROOT)}/" for f in folders if f.exists()))]
    return {"site": [("Public site", "./build serve site")],
            "review": [("Review site", "./build serve")],
            "slides": [("Slides", "./build open slides")]}[what]


def main(argv=None) -> int:
    global REPORT
    argv = sys.argv[1:] if argv is None else list(argv)
    verbose = "--verbose" in argv  # anywhere, as --no-color
    argv = [a for a in argv if a != "--verbose"]
    if "--no-color" in argv:  # anywhere, for every command and the tools they run
        argv = [a for a in argv if a != "--no-color"]
        console.disable()
        ENV["NO_COLOR"] = "1"
    parser = argparse.ArgumentParser(prog="./build", add_help=False)
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")
    parsers = {}
    for _, name, summary, details in COMMANDS:
        parsers[name] = sub.add_parser(name, help=summary, description=details,
                                       formatter_class=argparse.RawDescriptionHelpFormatter)
    parsers["serve"].add_argument("which", nargs="?", choices=["review", "site"],
                                  default="review", help="review (default) or site")
    parsers["serve"].add_argument("--port", type=int, default=8000, help="default 8000")
    parsers["serve"].add_argument("--no-open", dest="open", action="store_false",
                                  help="do not open the browser")
    parsers["open"].add_argument("name", nargs="?", default="poly",
                                 help="poly (default), td-1-enonce, td-1-corrige…, transparents (16:9), "
                                      "transparents-4x3, slides")
    parsers["open"].add_argument("--drafts", action="store_true", help="the teachers' edition")
    parsers["pdf"].add_argument("--drafts", action="store_true",
                                help="the teachers' edition: drafts and every solution")
    parsers["pdf"].add_argument("--open", action="store_true", help="open the poly when built")
    parsers["tp"].add_argument("--drafts", action="store_true", help="also the notebooks with solutions")
    for name in ("site", "review"):
        parsers[name].add_argument("--full", action="store_true", help="render every page")
    parsers["slides"].add_argument("--open", action="store_true", help="open them in the browser")
    for name in ("serve", "open", "pdf", "tp", "site", "review", "slides", "all"):
        parsers[name].add_argument("--lang", help="only this language (default: the language "
                                   "of the course and its translations)")
    parsers["lock"].add_argument("--upgrade", action="store_true",
                                 help="move to the latest versions that pyproject.toml allows")
    parsers["prune"].add_argument("--days", type=int, default=60, help="default 60")
    parsers["prune"].add_argument("--dry-run", action="store_true", help="only list")

    # no command, help, -h: the overview; help <command>: its details
    if not argv or argv[0] in ("help", "-h", "--help"):
        if len(argv) > 1 and argv[1] in parsers:
            print(parsers[argv[1]].format_help())
        else:
            print(overview())
        return 0
    if argv[0] not in parsers:
        console.error(f"./build: unknown command {argv[0]!r}\n")
        print(overview(), file=sys.stderr)
        return 2
    args = parser.parse_args(argv)

    try:
        REPORT = report.Report(document_language(), verbose)
        if args.command in ("pdf", "tp", "site", "review", "slides", "all", "serve", "test"):
            REPORT.drift(ROOT)
        if args.command == "pdf":
            for language in build_languages(args.lang):
                pdf = build_pdf(args.drafts, language)
            REPORT.done(results("pdf", args.lang))
            if args.open:
                open_file(pdf)
        elif args.command == "tp":
            for language in build_languages(args.lang):
                build_tp(args.drafts, language)
            REPORT.done(results("tp", args.lang))
        elif args.command in ("site", "review"):
            build_sites(args.command == "review", args.lang, full=args.full)
            REPORT.done(results(args.command, args.lang))
        elif args.command == "slides":
            build_sites(False, args.lang, only=["slides.qmd"])
            REPORT.done(results("slides", args.lang))
            if args.open:
                open_document("slides", False, args.lang)
        elif args.command == "all":
            for language in build_languages(args.lang):
                build_pdf(language=language)
                build_tp(language=language, assembled=True)
            build_sites(False, args.lang)
            build_sites(True, args.lang)
            REPORT.done([row for what in ("pdf", "tp", "site", "review")
                         for row in results(what, args.lang)])
        elif args.command == "serve":
            serve(args.which == "review", args.port, args.open, args.lang)
        elif args.command == "stop":
            if not stop():
                say(tr("no ./build serve running in this checkout"))
        elif args.command == "open":
            open_document(args.name, args.drafts, args.lang)
        elif args.command == "lean":
            lean_status(force=True)
        elif args.command == "lock":
            lock_python(args.upgrade)
        elif args.command == "test":
            test()
        elif args.command == "data":
            data()
        elif args.command == "clean":
            clean()
        elif args.command == "prune":
            prune(args.days, args.dry_run)
    except BuildError as e:
        REPORT.give_warnings()
        console.error(f"{e}")
        return 1
    except KeyboardInterrupt:
        step("\n" + tr("Interrupted"))
        return 130  # the status of a program stopped by Ctrl-C
    return 0


if __name__ == "__main__":
    sys.exit(main())
