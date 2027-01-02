"""The build tool: one entry point for everything that is built, checked or served.

Run ./build (or ./build help) for the list of commands, ./build help <command> for the
details of one; the text is HELP below.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import colab
import console
import data_check
import environments
import host
import lean_library
import lock
import phone
import report
import reproducible
import search_index
import server
import site_resources
import verify
from assembler import about, checks
from host import BuildError, say, say_ok, step, tr

# Inputs of every page of a site (besides its own page and the content it includes).
GLOBAL_INPUTS = ["render/_quarto.yml", *host.LOCAL_STYLES,
                 "render/_quarto-generated.yml", "render/_quarto-review.yml",
                 "tools/render", "render/ocots-style", "render/assets",
                 "content/macros.tex", "content/references.bib"]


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
        return host.RENDER / self.folder

    @property
    def home(self) -> Path:
        """Where the pages are seen: the site of the original language, <code>/ for a translation."""
        root = host.RENDER / ("_review" if self.review else "_site")
        return root / self.language if self.language else root

    @property
    def language_code(self) -> str:
        """The code of this site's language (None means the language of the course)."""
        return host.language_code(self.language)

    @property
    def state(self) -> Path:
        kind = "review" if self.review else "site"
        return host.INTERNAL / "cache" / kind / f"{self.language_code}.json"


# In the state of a site, beside its pages: the resources that Quarto copies (site_resources.py).
RESOURCES = "resources"

# Where Quarto writes the PDFs and notebooks, before ./build copies them into out/.
SCRATCH = "_build"


# The commands that write in render/ or out/: one at a time in a checkout (lock.py). ./build serve
# holds the lock during each of its builds, not between them.
BUILDS = {"pdf", "tp", "site", "review", "slides", "all", "test", "lean", "clean"}


def one_build(command: str) -> contextlib.AbstractContextManager[None]:
    return lock.one_build(host.INTERNAL / "build.lock", command)


# What the checks of this command found (checks.py): ./build test writes it.
RESULTS = checks.Results()


# ---------------------------------------------------------------- steps

STYLE = host.RENDER / "ocots-style"
# the tokens of this publication only, overriding some of ocots-style's (optional)
STYLE_TOKENS = host.RENDER / "style.toml"
# the model of the site chosen by the author (content/metadata.toml: model), written as
# tokens for ocots-style ([style] model), after style.toml
STYLE_MODEL = host.RENDER / "_build/model.toml"
# the files of this repository that the style linter checks (besides ocots-style's own)
STYLE_LINT = ["--web", "render/*.scss",
              "--web", "render/assets/*.html", "--web", "render/assets/*.js",
              "--web", "tools/render/assets/*.html",
              "--web", "tools/render/filters/*.lua",
              "--web", "tools/render/filters/ocots/*.lua", "--web", "content/figures/*.ojs",
              "--tex", "content/figures/*.tex"]
# tools/render/templates/poly.latex is not linted: the linter of design-tokens v0.2.0 takes the
# class ocots-book for a colour (it knows only ocots-paper); see docs/pilote.md.


def theme() -> None:
    """The style (submodule ocots-style): generate the Sass and LaTeX colours of the tokens,
    lint the styles, write the style guide page of the review build."""
    if not (STYLE / "bin/ocots-style").exists():
        raise BuildError("render/ocots-style is missing: git submodule update --init")
    own = style_tokens(tomllib.loads((host.ROOT / "content/metadata.toml").read_text()))
    cmd = [sys.executable, str(STYLE / "bin/ocots-style")]
    host.run_detail(cmd + ["build", *own])
    host.run_detail(cmd + ["lint", *own, "--root", str(host.ROOT), *STYLE_LINT])
    host.run_detail(cmd + ["styleguide", *own, "render/style.qmd", "--note",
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

# The files that Quarto and LaTeX read in every document, whether or not it needs them.
NEEDED = {"content/macros.tex": "the macros of the formulas",
          "content/references.bib": "the bibliography"}


def check_needed() -> None:
    """Said here: without one of them, Quarto stops far from the cause."""
    for name, what in NEEDED.items():
        if not (host.ROOT / name).is_file():
            raise BuildError(f"{name} is missing: {what} (the file may be empty)")


def assemble(edition: str, language: str | None = None, output: str = SCRATCH,
             review: bool = False) -> Path:
    """Assemble an edition in a language; Quarto will write into render/<output>."""
    global _themed
    check_needed()
    if not _themed:  # once per command: the style does not depend on the edition
        with checking("style"):
            theme()
        _themed = True
    lean_library.lean_status()
    assembly = host.assembly_dir(edition, language)
    messages = host.INTERNAL / "messages.json"  # its warnings, given once at the end of the build
    messages.parent.mkdir(parents=True, exist_ok=True)
    messages.unlink(missing_ok=True)
    r = subprocess.run([sys.executable, "tools/assembler/assemble.py", "--edition", edition,
                        "--messages", str(messages),
                        *(["--language", language] if language else []),
                        "--assembly-dir", str(assembly),
                        "--output-dir", output, *(["--review"] if review else [])],
                       cwd=host.ROOT, check=False)
    if messages.exists():
        said = json.loads(messages.read_text())
        host.REPORT.warn(said["warnings"])
        RESULTS.add(host.language_code(language), said.get("checks", {}))
        if said["summary"]:
            host.REPORT.detail(said["summary"])
    if r.returncode != 0:
        raise BuildError("the assembler stopped (see the errors above)")
    return assembly


def prune(days: int = 60, dry_run: bool = False) -> None:
    """Remove the folders of the stores (Lean packages, Python environments) not used for
    DAYS days (a later build creates or downloads them again)."""
    for none, store in ((tr("no shared Lean packages"), lean_library.LEAN_STORE),
                        (tr("no shared Python environments"), environments.PYTHON_STORE)):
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


# Les figures du site sont agrandies d'autant (tools/tikz2svg.sh) : leur texte garde, relativement
# au texte de la page, la taille qu'il a dans le PDF.
FIGURE_SCALE = 1.25
TOKENS = host.RENDER / "ocots-style/tokens.toml"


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
    if not (host.ROOT / "content/figures").exists():
        return
    shared = [host.ROOT / "content/macros.tex", host.ROOT / "tools/tikz2svg.sh", TOKENS,
              host.ROOT / "tools/render/templates/tikz-figures.tex",
              host.ROOT / "render/ocots-style/latex/ocots-tokens.tex", *host.files_under("data")]
    newest_shared = max(f.stat().st_mtime for f in shared if f.exists())
    out = host.RENDER / "generated"
    out.mkdir(parents=True, exist_ok=True)
    width = figure_width(TOKENS)
    old = []
    for tex in sorted((host.ROOT / "content/figures").glob("*.tex")):
        svg = out / f"{tex.stem}.svg"
        if not svg.exists() or svg.stat().st_mtime < max(tex.stat().st_mtime, newest_shared):
            old.append((tex, svg))
    if old:
        def text(i: int) -> str:
            return tr("figure {name}", name=old[i][0].stem)

        with console.progress(text(0), len(old)) as update:
            def done(i: int) -> None:
                host.REPORT.result(text(i))
                update(text(min(i + 1, len(old) - 1)), i + 1)
            host.run_together([["tools/tikz2svg.sh", str(tex), str(svg), width, str(FIGURE_SCALE)]
                               for tex, svg in old], done)
    (out / "data").mkdir(parents=True, exist_ok=True)
    for csv in (host.ROOT / "data").glob("*.csv"):
        target = out / "data" / csv.name
        if not target.exists() or target.read_bytes() != csv.read_bytes():
            shutil.copyfile(csv, target)


def part(title: str, language: str | None) -> None:
    """Say what is built now, with its language when the document has several."""
    several = len(host.build_languages()) > 1
    host.REPORT.part(title, host.language_code(language) if several else None)


def chosen_pdfs(names: list[str], pdfs: list[dict]) -> list[dict]:
    """The documents asked for by their NAMES, all of them without names; `transparents` is the
    slides in both formats."""
    if not names:
        return pdfs
    built = [doc["name"] for doc in pdfs]
    wanted = set()
    for name in names:
        found = {n for n in built if n == name
                 or name == "transparents" and n.startswith("transparents-")}
        if not found:
            raise BuildError(f"no PDF {name!r}; there are: {', '.join(built)}")
        wanted |= found
    return [doc for doc in pdfs if doc["name"] in wanted]


def part_warnings(log: Path) -> list[str]:
    """The parts whose text is longer than their page: latex-template says so in the log."""
    if not log.exists():
        return []
    parts = re.findall(r"Le texte de la partie (\w+) depasse sa page",
                       log.read_text(errors="replace"))
    return [f"the text of part {p} is longer than its page: make it shorter"
            for p in dict.fromkeys(parts)]


def build_pdf(drafts: bool = False, language: str | None = None,
              names: list[str] | None = None) -> Path:
    """Every PDF of the edition: the poly, and the statement (and solutions) of each tutorial.

    In the public edition (the students'), the solutions of a tutorial are built only when
    published (content/structure.toml). The drafts edition writes <name>-drafts.pdf.
    With NAMES, only these documents; the PDFs already built stay.
    """
    edition = "dev" if drafts else "public"
    part("PDF, teachers' edition" if drafts else "PDF", language)
    assembly = assemble(edition, language)
    out = host.pdf_dir(language)
    out.mkdir(parents=True, exist_ok=True)
    docs = host.documents(edition, language)
    first = None
    # the notebooks: ./build tp
    pdfs = chosen_pdfs(names or [], [doc for doc in docs if doc.get("format") != "ipynb"])
    for i, doc in enumerate(pdfs):
        t = time.time()
        name = doc["name"]
        target = out / (f"{name}-drafts.pdf" if drafts else f"{name}.pdf")
        with console.progress(target.name, len(pdfs)) as update:
            update(target.name, i)
            host.run(["quarto", "render", f"{name}.qmd", "--to", "pdf"], cwd=host.RENDER)
        for text in part_warnings(host.RENDER / f"{name}.log"):
            console.warning(f"{target.name}: {text}")
        rendered = host.RENDER / SCRATCH / f"{name}.pdf"
        shutil.copyfile(rendered, target)
        rendered.unlink()  # the sites get the PDFs of their own edition (build_site)
        host.run_detail([sys.executable, "tools/check_numbering.py", f"render/{name}.aux",
                    str(assembly / "numbering.json"), *doc["files"]])
        host.REPORT.result(target.name, time.time() - t)
        shutil.copyfile(host.RENDER / f"{name}.aux", assembly / f"{name}.aux")
        first = first or target
    return first


def check_notebook_math(notebook: Path) -> None:
    """A notebook must not use the macros of content/macros.tex: the KaTeX of VS Code and
    of JupyterLab does not know them (the filter writes them out)."""
    names = re.findall(r"command\*?\s*\{\\(\w+)\}", (host.ROOT / "content/macros.tex").read_text())
    if not names:
        return
    used = re.compile(r"\\(" + "|".join(names) + r")(?![A-Za-z])")
    cells = json.loads(notebook.read_text())["cells"]
    found = sorted({m for c in cells if c["cell_type"] == "markdown"
                    for m in used.findall("".join(c["source"]))})
    if found:
        shown = notebook.relative_to(host.ROOT) if notebook.is_relative_to(host.ROOT) else notebook
        raise BuildError(f"{shown}: macros left in the text "
                         f"({', '.join('\\' + f for f in found)}): KaTeX will not render them")


# what a run of the author leaves in the folder of a practical work
LEFTOVERS = {".venv", "__pycache__", ".ipynb_checkpoints", ".DS_Store"}


def public_folder(notebook: str, language: str | None) -> tuple[str, str] | None:
    """The address of the raw files of a notebook in the public repository, and the language
    of the edition; None without a public repository."""
    path = host.ROOT / "content/metadata.toml"
    meta = tomllib.loads(path.read_text()) if path.exists() else {}
    if not meta.get("repository"):
        return None
    code = language or meta.get("language", "en")
    sub = f"{code}/" if code in meta.get("translations", []) else ""
    return (f"https://raw.githubusercontent.com/{meta['repository']}/main/tp/{sub}{notebook}/",
            code)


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
    environments.quarto_julia()
    out = host.tp_dir(language)
    out.mkdir(parents=True, exist_ok=True)
    for doc in host.documents(edition, language):
        if doc.get("format") != "ipynb":
            continue
        t = time.time()
        notebook = doc["notebook"]
        env = environments.quarto_env(doc)  # may create the environment of its language, and say so
        with console.progress(notebook):
            host.run(["quarto", "render", f"{doc['name']}.qmd", "--to", "ipynb",
                      *environments.quarto_options(doc)],
                     cwd=host.RENDER, env=env)
        rendered = host.RENDER / SCRATCH / f"{notebook}.ipynb"
        folder = out / notebook
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        shutil.copyfile(rendered, folder / f"{notebook}.ipynb")
        check_notebook_math(folder / f"{notebook}.ipynb")
        rendered.unlink()
        source = host.ROOT / "content" / doc["folder"]
        # the environment of the other languages is not in the archive (#47): the Julia
        # project and the .jl files for a Python notebook, the Python files for a Julia one
        python = doc.get("proglang") == "python"
        other = environments.JULIA_FILES if python \
            else environments.PYTHON_FILES if doc.get("proglang") == "julia" else set()
        other_suffix = {"python": ".jl", "julia": ".py"}.get(doc.get("proglang"))
        for f in sorted(source.rglob("*")):
            if (f.is_file() and f.suffix not in (".qmd", other_suffix) and f.name not in other
                    and not LEFTOVERS & set(f.relative_to(source).parts)):
                target = folder / f.relative_to(source)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, target)
        if python and environments.python_locked(source):
            environments.export_requirements(source, folder / "requirements.txt")
        public = public_folder(notebook, language)
        if public:
            base, code = public
            files = sorted(f.relative_to(folder).as_posix() for f in folder.rglob("*")
                           if f.is_file() and f.suffix != ".ipynb")
            colab.add_cell(folder / f"{notebook}.ipynb", base=base, files=files, python=python,
                           packages=colab.packages(source) if python else [], language=code)
        reproducible.normalise(folder / f"{notebook}.ipynb")
        reproducible.archive(folder, out / f"{notebook}.zip")
        host.REPORT.result(notebook, time.time() - t)


def site_pages(docs: list[dict]) -> list[str]:
    """The HTML pages, from the generated project file (the PDF excluded)."""
    text = (host.RENDER / "_quarto-generated.yml").read_text()
    block = text.split("render:", 1)[1].split("website:", 1)[0]
    pages = re.findall(r"^\s*-\s*(\S+\.qmd)\s*$", block, re.MULTILINE)
    pdfs = {f"{d['name']}.qmd" for d in docs}
    return [p for p in pages if p not in pdfs]


def page_inputs(page: str, bricks: dict, assembly: Path) -> list[Path]:
    wrapper = host.RENDER / page
    inputs = [wrapper]
    for inc in re.findall(r"\{\{< include (\S+) >\}\}", wrapper.read_text()):
        inputs.append(Path(os.path.normpath(host.RENDER / inc)))  # content/, or render/proglang/
    # the images of the home page: Quarto copies them when it renders the page
    inputs += [host.RENDER / image for image in
               re.findall(r"!\[\]\((generated/[^)\s]+)\)", wrapper.read_text())]
    html = page.removesuffix(".qmd") + ".html"
    for b in bricks.values():  # the files shown in the code drawers of its figures
        fig = b.get("figure")
        if fig and (b.get("page") == html or page == "slides.qmd"):
            inputs += [host.ROOT / f for f in [fig["tex"], fig.get("ojs"), *fig["scripts"]] if f]
    for g in GLOBAL_INPUTS:
        inputs += host.files_under(g)
    # not the .aux that ./build pdf leaves there: the assembler reads them for "Lecture notes,
    # p. 7", which is in the wrapper; as inputs, they had every page rendered after ./build pdf
    inputs += sorted(f for f in assembly.rglob("*") if f.is_file() and f.suffix != ".aux")
    return inputs


def input_kind(rel: str, page: str) -> str:
    """What a file, relative to the repository, is for a page: said when the page is rendered
    again. The texts are messages of report.py."""
    if rel.startswith("tools/"):
        return "engine"
    if rel.startswith(("render/ocots-style/", "render/assets/")) or rel in host.LOCAL_STYLES:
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


def fingerprints(paths: list[Path], known: dict[Path, str]) -> dict[str, str]:
    """The hash of each file, by its path in the repository; KNOWN keeps those already read (the
    pages have most of their inputs in common)."""
    for p in paths:
        if p not in known:
            known[p] = hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.exists() else "missing"
    return {p.relative_to(host.ROOT).as_posix(): known[p] for p in paths}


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
            host.REPORT.detail(f"{page.removesuffix('.qmd')} <- {f}")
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
    for code in host.course_languages()[1]:
        for page in folder.glob(f"*.{code}.html"):
            page.unlink()


def build_site(site: Site, full: bool = False, only: list[str] | None = None) -> int:
    """Render the pages of a site whose inputs changed (among `only`); return their number.
    A translation has its own site, copied into <code>/ of the site of the course's language."""
    language = site.language
    part("Review site" if site.review else "Public site", language)
    assembly = assemble(site.edition, language, site.folder, site.review)
    pdfs = host.pdf_dir(language)
    tps = host.tp_dir(language)
    figures()
    environments.instantiate(site.edition, language)
    docs = host.documents(site.edition, language)
    pages = [p for p in site_pages(docs) if only is None or p in only]
    state = json.loads(site.state.read_text()) if site.state.exists() else {}
    bricks = json.loads((assembly / "numbering.json").read_text())["bricks"]
    t = time.time()
    known: dict[Path, str] = {}
    prints = {page: fingerprints(page_inputs(page, bricks, assembly), known) for page in pages}
    todo = [page for page in pages if full or state.get(page) != prints[page]
            or not (site.output / (page.removesuffix(".qmd") + ".html")).exists()]
    cause = reasons(todo, state, prints, full) if todo else ""
    # after the pages: a resource that the build writes is known by now
    resources = fingerprints(site_resources.files(), known)
    old = state.get(RESOURCES, {})
    changed = {f for f in old.keys() | resources.keys() if old.get(f) != resources.get(f)}
    site_resources.forget(site.output, changed)
    if changed and pages and not todo:  # Quarto copies them with any page: one is enough
        todo = pages[:1]
        cause = tr("resource changed") + (f" ({next(iter(changed))})" if len(changed) == 1 else "")
    if todo:
        if len(todo) == 1:
            host.REPORT.note(tr("{name} to render: {why}", name=todo[0].removesuffix(".qmd"),
                                why=cause))
        else:
            host.REPORT.note(tr("{todo} of {total} pages to render: {why}", todo=len(todo),
                           total=len(pages), why=cause))
        with host.REPORT.working("", len(todo)) as update:
            for i, page in enumerate(todo):
                name = page.removesuffix(".qmd")
                update(name, i)
                started = time.time()
                doc = environments.page_doc(page, docs)
                host.run(["quarto", "render", page, "--profile", site.profile,
                          *environments.quarto_options(doc)],
                         cwd=host.RENDER, env=environments.quarto_env(doc))
                host.REPORT.detail(f"{name} ({time.time() - started:.0f} s)")
    state |= prints | {RESOURCES: resources}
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
        host.REPORT.result(tr("1 page rendered: {name}", name=todo[0].removesuffix(".qmd")),
                      time.time() - t)
    elif todo:
        host.REPORT.result(tr("{n} pages rendered", n=len(todo)), time.time() - t)
    elif not host.REPORT.compact:
        host.REPORT.result(tr("1 page, up to date") if len(pages) == 1
                      else tr("{total} pages, all up to date", total=len(pages)))
    if not pdf and not host.REPORT.compact:
        host.REPORT.note(tr("no PDF yet for its link: ./build pdf"))
    if language:  # the site of a translation: in <code>/ of the site
        shutil.rmtree(site.home, ignore_errors=True)
        shutil.copytree(site.output, site.home)
    place_activities(site.home, json.loads((assembly / "numbering.json").read_text()), language)
    if language:
        host.REPORT.detail(f"-> {site.home.relative_to(host.ROOT)}")
    return len(todo)


def build_sites(review: bool, language: str | None = None, full: bool = False,
                only: list[str] | None = None) -> int:
    """The site (or the review build) in every language, or in one (--lang)."""
    return sum(build_site(Site(review, lang), full, only)
               for lang in host.build_languages(language))


def serve(review: bool, port: int, open_browser: bool, language: str | None = None) -> None:
    """Serve a site, built in every language or in one (--lang), and rebuild it on every change."""
    which = "review" if review else "site"

    def rebuild() -> None:
        global RESULTS
        RESULTS = checks.Results()  # nobody reads them here: they must not pile up
        with one_build(f"serve {which}"):
            build_sites(review, language)
    server.serve(which, Site(review).home, rebuild, port, open_browser)


def open_file(path: Path) -> None:
    if not path.exists():
        raise BuildError(f"{path.relative_to(host.ROOT)} does not exist: build it first")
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
        language = host.build_languages(language)[0]
    if name == "slides":
        return open_file(Site(False, language).home / "slides.html")
    if name == "transparents":  # the slides in PDF, in 16:9; transparents-4x3 for the other
        name = "transparents-16x9"
    folder = host.pdf_dir(language)
    path = folder / f"{name}{'-drafts' if drafts else ''}.pdf"
    if not path.exists():
        built = sorted(f.stem for f in folder.glob("*.pdf"))
        raise BuildError(f"{path.relative_to(host.ROOT)} does not exist (./build pdf"
                         f"{' --drafts' if drafts else ''}). Built: {', '.join(built) or 'none'}")
    open_file(path)


# ---------------------------------------------------------------- other commands

def check_quarto() -> None:
    """The Quarto files of the repository load what they must: the filter and the scripts of the
    engine and of design-tokens, and each style sheet of the repository. A forgotten one gives no error in Quarto."""
    text = "\n".join(p.read_text() for p in (host.RENDER / "_quarto.yml",
                                               host.RENDER / "_slides.yml")
                     if p.exists())
    scripts = {p.name for p in (host.ENGINE / "render/assets").glob("*.html")}
    if "[[tp]]" not in (host.ROOT / "content/structure.toml").read_text():
        scripts -= {"tp-language.html"}  # the choice of the language of a practical work
    wanted = ["engine/filters/ocots.lua", *(f"engine/assets/{name}" for name in sorted(scripts)),
              *(p.name for p in sorted(host.RENDER.glob("*.scss"))),
              *(f"{STYLE.name}/assets/{p.name}" for p in sorted((STYLE / "assets").glob("*.html")))]
    missing = [name for name in wanted if name not in text]
    if missing:
        raise BuildError(f"render/_quarto.yml or _slides.yml does not load {', '.join(missing)}")


@contextlib.contextmanager
def checking(name: str) -> Iterator[None]:
    """A check that ./build runs itself: it ran, or it failed with the message that stops the
    build."""
    try:
        yield
    except BuildError as e:
        RESULTS.ran(name, errors=[without_paths(str(e))])
        raise
    RESULTS.ran(name)


def without_paths(message: str) -> str:
    """A message without the folders of this machine: checks.json is copied into reports."""
    return message.replace(sys.executable, "python3").replace(f"{host.ROOT}/", "")


def check_personal_data() -> None:
    """The check of personal data; what it refuses is counted, never named (checks.json)."""
    count = host.INTERNAL / "refused"
    count.parent.mkdir(parents=True, exist_ok=True)
    count.unlink(missing_ok=True)
    try:
        host.run([sys.executable, "tools/donnees_personnelles.py"], quiet=False,
                 env={"OCOTS_REFUSED": str(count)})
    except BuildError:
        n = count.read_text() if count.exists() else None
        RESULTS.ran("personal-data", errors=[
            f"{n} file(s) refused: ./build test names them" if n else "nothing could be checked"])
        raise
    finally:
        count.unlink(missing_ok=True)
    RESULTS.ran("personal-data")


def git_state() -> dict:
    """The commit of the repository, and whether files changed since; null outside git."""
    def git(*args: str) -> str | None:
        try:
            r = subprocess.run(["git", *args], cwd=host.ROOT, capture_output=True, text=True,
                               check=False)
        except OSError:
            return None
        return r.stdout.strip() if r.returncode == 0 else None
    commit, changes = git("rev-parse", "HEAD"), git("status", "--porcelain")
    return {"commit": commit, "modified": None if changes is None else bool(changes)}


def write_checks(state: dict) -> None:
    """out/internal/checks.json: what each check found, for a program (docs/checks.md)."""
    path = checks_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = about.pin(host.ROOT, "tools")
    path.write_text(json.dumps({"format": checks.FORMAT, "engine": engine and engine.display,
                                **state, "checks": RESULTS.as_json()},
                               indent=1, ensure_ascii=False) + "\n")


def checks_file() -> Path:
    return host.INTERNAL / "checks.json"


def test() -> None:
    """Check the repository. The tests of the engine and of the style are run by their own CI."""
    global RESULTS
    RESULTS = checks.Results()
    checks_file().unlink(missing_ok=True)
    state = git_state()  # before the checks: the text that they read
    try:
        run_checks()
    finally:
        write_checks(state)


def run_checks() -> None:
    on = host.build_settings()
    host.REPORT.part("Checks")
    # its fingerprint covers every source: nothing to do again when it is the same
    if on.lean:
        with checking("lean-library"):
            lean_library.lean_status()
    else:
        RESULTS.skipped("lean-library", "off in build.toml")
    with checking("quarto-files"):
        check_quarto()
    if on.personal_data:
        check_personal_data()
    else:
        RESULTS.skipped("personal-data", "off in build.toml")
    tested = on.julia and (host.ROOT / "code/Project.toml").exists()  # code/ is a package
    if tested:
        with checking("julia-tests"):
            host.run(["julia", "--project=.", "-e", "using Pkg; Pkg.test()"], cwd=host.ROOT / "code")
    else:
        RESULTS.skipped("julia-tests", "no package in code/" if on.julia else "off in build.toml")
    # the skeleton of every translation, then the links of the statements and the axioms of the
    # Lean library
    languages = [*host.build_languages()[:-1], None]
    for i, language in enumerate(languages, 1):
        RESULTS.last = {}
        try:
            assemble("dev", *([language] if language else []))
        except BuildError as e:
            RESULTS.stopped(without_paths(str(e)), last=i == len(languages))
            raise
        except BaseException:  # an interruption, a crash: the text was not checked to its end
            RESULTS.stopped(None, last=False)
            raise
    done = [tr("style"), tr("every language assembled"), *([tr("personal data")] if on.personal_data else []),
            *(["Julia"] if tested else []), *(["Lean"] if on.lean else [])]
    host.REPORT.give_warnings()
    say_ok("\n✓ " + tr("All checks passed: {names}", names=", ".join(done)))


def data() -> None:
    if not host.build_settings().julia:
        say(tr("Julia is off in build.toml ([steps] julia)"))
        return
    exp = host.ROOT / "code/experiments"
    if not exp.exists():
        say(tr("no experiments (code/experiments)"))
        return
    julia = ["julia"]
    if (exp / "Project.toml").exists():  # without it, the scripts use no package
        julia.append("--project=.")
        host.run([*julia, "-e", "using Pkg; Pkg.instantiate()"], cwd=exp)
    for script in sorted(exp.glob("*.jl")):
        if script.name != "common.jl":
            step(tr("experiment: {name}", name=script.name))
            host.run([*julia, script.name], cwd=exp, quiet=False)


GENERATED = ["render/_quarto-generated.yml", "render/index.qmd", "render/poly.qmd", "render/slides.qmd", "render/style.qmd",
             "render/part-*.qmd", "render/sec-*.qmd", "render/chap-*.qmd", "render/td-*", "render/exam-*",
             "render/poly.*", "render/transparents*"]


def clean() -> None:
    server.stop()  # their state is in out/
    for d in [host.OUT, host.RENDER / ".quarto", host.RENDER / "generated", host.RENDER / "engine",
              host.RENDER / "site_libs",
              *host.RENDER.glob("_site*"), *host.RENDER.glob("_review*"), host.RENDER / SCRATCH]:
        shutil.rmtree(d, ignore_errors=True)
    for pattern in GENERATED:
        for f in host.ROOT.glob(pattern):
            if f.is_file() and f.suffix != ".scss":  # a style sheet is a source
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
     """./build pdf              every PDF
./build pdf poly         only this one, or these: td-1-enonce, transparents (16:9 and 4:3)…

Every PDF of the public edition, the students' one (published sections only):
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
are run by the CI of their own repositories.
What each check found is also in out/internal/checks.json, for a program (docs/checks.md)."""),
    ("Check", "checks", "run the scripts of code/checks, which check the statements",
     """./build checks         every script of code/checks
./build checks tir     only those whose name contains "tir"

Each script checks a statement of the course, is named after its label (def:tir is
def-tir.jl) and fails when its claim is false. Each runs in its own process, a few at a
time; those that fail are shown with their output, and the command stops with an error.
It also stops when no script matches. A name that is not the label of a statement or of a
section is reported. common.jl is shared by the others, not run. A folder that does not
exist is not an error. A course that still has code/verifications is told to rename it.
Julia only: [steps] julia in build.toml does not matter here."""),
    ("Check", "phone", "find what is wider than the screen of a phone in the built site",
     """./build phone         every page of render/_site
./build phone poly     only those whose path contains "poly"

Opens each page of the built site (./build site first) in a headless Chrome, in a frame
390 wide and 844 high, and reports what makes it scroll sideways: the page, the nearest
label (or else the last heading before it), the tag and how far it reaches. What scrolls
inside its own box, or is clipped by one, is accepted. Exit code 1 when a page is too wide or
could not be measured. It needs Chrome (CHROME, or the usual places): without one it says
that it was skipped, never that the pages passed. Not a part of ./build test: it takes a
minute or two."""),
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
TOML). A build never runs them: the data are versioned. Takes a few minutes.
--check runs them away from data/, which it never changes, and compares: text exactly, numbers
within a tolerance (rtol = 1e-8, atol = 1e-12, or the table [check] of data/<name>.toml). It
stops with an error when a table differs, and runs whatever [steps] julia says.
Scripts that use a package need code/experiments/Project.toml; the others need nothing."""),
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
        return host.course_languages()[0]
    except (OSError, tomllib.TOMLDecodeError):
        return "en"


def results(what: str, only: str | None) -> list[tuple[str, str]]:
    """Where to find what a command built, or how to look at it."""
    if what in ("pdf", "tp"):
        folder = host.pdf_dir if what == "pdf" else host.tp_dir
        folders = [folder(language) for language in host.build_languages(only)]
        return [("PDF" if what == "pdf" else "Notebooks",
                 "  ".join(f"{f.relative_to(host.ROOT)}/" for f in folders if f.exists()))]
    return {"site": [("Public site", "./build serve site")],
            "review": [("Review site", "./build serve")],
            "slides": [("Slides", "./build open slides")]}[what]


def run_command(args: argparse.Namespace) -> None:
    """What the command line asks for."""
    if args.command == "pdf":
        for language in host.build_languages(args.lang):
            pdf = build_pdf(args.drafts, language, args.names)
        host.REPORT.done(results("pdf", args.lang))
        if args.open:
            open_file(pdf)
    elif args.command == "tp":
        for language in host.build_languages(args.lang):
            build_tp(args.drafts, language)
        host.REPORT.done(results("tp", args.lang))
    elif args.command in ("site", "review"):
        build_sites(args.command == "review", args.lang, full=args.full)
        host.REPORT.done(results(args.command, args.lang))
    elif args.command == "slides":
        build_sites(False, args.lang, only=["slides.qmd"])
        host.REPORT.done(results("slides", args.lang))
        if args.open:
            open_document("slides", False, args.lang)
    elif args.command == "all":
        for language in host.build_languages(args.lang):
            build_pdf(language=language)
            build_tp(language=language, assembled=True)
        build_sites(False, args.lang)
        build_sites(True, args.lang)
        host.REPORT.done([row for what in ("pdf", "tp", "site", "review")
                     for row in results(what, args.lang)])
    elif args.command == "serve":
        serve(args.which == "review", args.port, args.open, args.lang)
    elif args.command == "stop":
        if not server.stop():
            say(tr("no ./build serve running in this checkout"))
    elif args.command == "open":
        open_document(args.name, args.drafts, args.lang)
    elif args.command == "checks":
        verify.run(args.word)
    elif args.command == "phone":
        phone.run(args.word)
    elif args.command == "lean":
        lean_library.lean_status(force=True)
    elif args.command == "lock":
        environments.lock_python(args.upgrade)
    elif args.command == "test":
        test()
    elif args.command == "data":
        data_check.run() if args.check else data()
    elif args.command == "clean":
        clean()
    elif args.command == "prune":
        prune(args.days, args.dry_run)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    verbose = "--verbose" in argv  # anywhere, as --no-color
    argv = [a for a in argv if a != "--verbose"]
    if "--no-color" in argv:  # anywhere, for every command and the tools they run
        argv = [a for a in argv if a != "--no-color"]
        console.disable()
        host.ENV["NO_COLOR"] = "1"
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
    parsers["pdf"].add_argument("names", nargs="*", metavar="name",
                                help="only these PDFs: poly, td-1-enonce, transparents… (default: all)")
    parsers["pdf"].add_argument("--drafts", action="store_true",
                                help="the teachers' edition: drafts and every solution")
    parsers["pdf"].add_argument("--open", action="store_true", help="open the first one when built")
    parsers["tp"].add_argument("--drafts", action="store_true", help="also the notebooks with solutions")
    for name in ("site", "review"):
        parsers[name].add_argument("--full", action="store_true", help="render every page")
    parsers["slides"].add_argument("--open", action="store_true", help="open them in the browser")
    for name in ("serve", "open", "pdf", "tp", "site", "review", "slides", "all"):
        parsers[name].add_argument("--lang", help="only this language (default: the language "
                                   "of the course and its translations)")
    parsers["checks"].add_argument("word", nargs="?",
                                   help="only the scripts whose name contains it (default: all)")
    parsers["phone"].add_argument("word", nargs="?",
                                  help="only the pages whose path contains it (default: all)")
    parsers["data"].add_argument("--check", action="store_true",
                                 help="compare data/ with what the scripts write, change nothing")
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
        host.REPORT = report.Report(document_language(), verbose)
        if args.command == "test":  # an older one would be read if a setting stops the build
            checks_file().unlink(missing_ok=True)
        if args.command in ("pdf", "tp", "site", "review", "slides", "all", "serve", "test"):
            host.REPORT.drift(host.ROOT)
            if host.build_settings().personal_data:
                host.REPORT.hook(host.ROOT)
        building = one_build(args.command) if args.command in BUILDS else contextlib.nullcontext()
        with building:
            run_command(args)
    except BuildError as e:
        host.REPORT.give_warnings()
        console.error(f"{e}")
        return 1
    except KeyboardInterrupt:
        step("\n" + tr("Interrupted"))
        return 130  # the status of a program stopped by Ctrl-C
    return 0


if __name__ == "__main__":
    sys.exit(main())
