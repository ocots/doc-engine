#!/usr/bin/env python3
"""The tree to publish: from this private repository (.dev) to the public one.

The public repository receives only what the public edition produces, that of the students;
never the sources (content/, views/, tools/). The tree:

    README.md            generated: title, line of the version, links
    LICENSE.md           that of this repository: content CC BY 4.0, code MIT
    pdf/                 the lecture notes, the statement of each TD, the subject of each
                         published exam (and the published solutions)
    tp/<tp>/             the notebook of the students, its Project.toml, its Manifest.toml,
                         its files
    binder/Project.toml  the Julia environment of Binder: the packages of every TP, IJulia
    binder/requirements.txt, binder/runtime.txt
                         its Python packages and its version of Python
    site/                the site (GitHub Pages, by the workflow of the public repository)
    .github/workflows/pages.yml
    lean/, reproduce, REPRODUCE.md, reproduction/, .github/ISSUE_TEMPLATE/…
                         what lets a reader redo the proofs and the computations, and
                         report a mistake (reproduce.py)

Usage:
  tools/publish.py     builds the tree, checks it, and puts it in out/publication/

It builds the public edition first (./build pdf, tp, site: the artifacts, then the site that
takes them). Then it checks the tree: no source, no unpublished solution, no unpublished exam,
no personal data. out/publication/ holds a tree that passed, or does not exist: a refused tree
stays in out/publication-unverified/, to be looked at.

It sends nothing: ocots/publish-tool takes out/publication/ to the public repository.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tomllib
import zipfile
from html.parser import HTMLParser
from pathlib import Path

import console
import reproduce
import settings
from reproduce import contribute

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
TREE = OUT / "publication"  # a tree that passed the checks, or nothing
UNVERIFIED = OUT / "publication-unverified"  # where it is built, and stays if refused
SITE = ROOT / "render" / "_site"
LICENSE = ROOT / "LICENSE.md"  # recopié tel quel : la seule source des licences (#106)

PAGES = """# Le site du cours, construit dans le dépôt privé et publié ici par PR (site/).
name: Pages

on:
  push:
    branches: [main]
    paths: ["site/**"]
  workflow_dispatch: {}

permissions:
  contents: read
  pages: write
  id-token: write

concurrency:
  group: pages
  cancel-in-progress: false

jobs:
  deploy:
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with:
          path: site
      - id: deployment
        uses: actions/deploy-pages@v4
"""

# une version exacte dans un requirements.txt : « numpy==2.1.0 ; python_version < "3.13" »
PIN = re.compile(r"^(?P<name>[\w.-]+)==(?P<version>[^\s;]+)\s*(?:;\s*(?P<marker>.*))?$")


# un exercice d'un examen : son étiquette, dans la source, est aussi une ancre de sa page
EXERCISE = re.compile(r"#(exo:[A-Za-z0-9:_-]+)")


class PublishError(Exception):
    pass


def metadata(root: Path = ROOT) -> dict:
    return tomllib.loads((root / "content/metadata.toml").read_text())


def assembly_dir(root: Path = ROOT, edition: str = "public", language: str | None = None) -> Path:
    """The assembly of an edition, in the language of the course unless another is given."""
    language = language or metadata(root).get("language", "en")
    return root / "out/internal/assembly" / edition / language


def documents(root: Path = ROOT) -> list[dict]:
    path = assembly_dir(root) / "documents.json"
    if not path.exists():
        raise PublishError(f"{path.relative_to(root)} manque : ./build all d'abord")
    return json.loads(path.read_text())


def status() -> dict | None:
    """The status of the build, written by the assembly."""
    path = assembly_dir() / "status.json"
    return json.loads(path.read_text()) if path.exists() else None


def status_line() -> str:
    s = status()
    if s is None:
        return ""
    if s.get("version"):
        line = f"**Version {s['version']}**"
    elif s.get("after"):
        line = f"**Version de développement** (après {s['after']})"
    else:
        line = "**Version de développement**"
    return line + (f" · année {s['year']}" if s.get("year") else "")


def numberings(meta: dict) -> dict[str, dict]:
    """The numbering.json of each language, that of the course first."""
    return {code: json.loads((assembly_dir(language=code) / "numbering.json").read_text())
            for code in [meta.get("language", "en"), *meta.get("translations", [])]}


def binder_project(tps: list[Path]) -> str:
    """Les paquets de tous les TP, plus IJulia (le noyau des notebooks), pour Binder."""
    deps: dict[str, str] = {}
    compat: dict[str, str] = {}
    for folder in tps:
        if not (folder / "Project.toml").exists():  # a Python-only practical work (#47)
            continue
        p = tomllib.loads((folder / "Project.toml").read_text())
        deps.update(p.get("deps", {}))
        compat.update(p.get("compat", {}))
    deps["IJulia"] = "7073ff75-c697-5162-941a-fcdaad2a7d2a"
    lines = ["# Généré par tools/publish.py : les paquets des TP, pour Binder (repo2docker).",
             "[deps]"] + [f'{k} = "{v}"' for k, v in sorted(deps.items())]
    lines += ["", "[compat]"] + [f'{k} = "{v}"' for k, v in sorted(compat.items())]
    return "\n".join(lines) + "\n"


def binder_requirements(tps: list[Path]) -> str:
    """Les requirements de tous les TP Python, dédupliqués, pour Binder (repo2docker), qui
    n'a qu'un environnement : deux TP qui verrouillent deux versions d'un paquet sont refusés."""
    lines: list[str] = []
    pins: dict[tuple[str, str], tuple[str, str]] = {}  # (paquet, condition) : version, TP
    for folder in tps:
        reqs = folder / "requirements.txt"
        if not reqs.exists():
            continue
        for line in reqs.read_text().splitlines():
            line = line.strip()
            pin = PIN.match(line)
            if pin:
                key = (pin["name"].lower(), pin["marker"] or "")
                version, tp = pins.setdefault(key, (pin["version"], folder.name))
                if version != pin["version"]:
                    raise PublishError(f"Binder : {pin['name']} {version} ({tp}) et "
                                       f"{pin['version']} ({folder.name}) : verrouiller la même "
                                       "version dans les deux TP")
            if line and not line.startswith("#") and line not in lines:
                lines.append(line)
    return "\n".join(sorted(lines)) + "\n"


def binder_runtime(tps: list[Path]) -> str:
    """The version of Python for Binder: the highest of the minimums that the practical works ask
    for (requires-python). Without it, Binder takes its own default, which may be too old for the
    locked packages. Empty when no practical work asks for a version."""
    minimums = []
    for folder in tps:
        project = folder / "pyproject.toml"
        if project.exists():
            requires = tomllib.loads(project.read_text()).get("project", {}).get("requires-python", "")
            minimums += [(int(x), int(y)) for x, y in re.findall(r">=\s*(\d+)\.(\d+)", requires)]
    return "python-{}.{}\n".format(*max(minimums)) if minimums else ""


def write_binder(tree: Path, tps: list[Path]) -> None:
    """binder/: the environment of Binder, one for every practical work and both languages."""
    folder = tree / "binder"
    folder.mkdir()
    (folder / "Project.toml").write_text(binder_project(tps))
    for name, text in (("requirements.txt", binder_requirements(tps)),
                       ("runtime.txt", binder_runtime(tps))):
        if text.strip():
            (folder / name).write_text(text)


def build_tree(tree: Path) -> Path:
    meta = metadata()
    original = meta.get("language", "en")
    docs = documents()
    shutil.rmtree(tree, ignore_errors=True)
    (tree / "pdf").mkdir(parents=True)
    if not SITE.exists():
        raise PublishError("render/_site manque : ./build site d'abord")

    pdfs, tps = [], []
    for d in docs:
        if d.get("format") == "ipynb":
            nb = d["notebook"]
            src = OUT / original / "tp" / nb
            if not (src / f"{nb}.ipynb").exists():
                raise PublishError(f"out/{original}/tp/{nb}/ manque : ./build tp d'abord")
            shutil.copytree(src, tree / "tp" / nb)
            tps.append(tree / "tp" / nb)
        else:
            pdf = OUT / original / "pdf" / f"{d['name']}.pdf"
            if not pdf.exists():
                raise PublishError(f"out/{original}/pdf/{d['name']}.pdf manque : ./build pdf d'abord")
            shutil.copyfile(pdf, tree / "pdf" / pdf.name)
            pdfs.append(pdf.name)
    # les traductions (metadata.toml : translations) : pdf/<code>/, tp/<code>/<tp>/ (où les
    # liens Binder et Colab du site traduit les cherchent) ; leur site est dans site/<code>/
    for code in meta.get("translations", []):
        for d in docs:
            if d.get("format") == "ipynb":
                nb = d["notebook"]
                src = OUT / code / "tp" / nb
                if not (src / f"{nb}.ipynb").exists():
                    raise PublishError(f"out/{code}/tp/{nb}/ manque : ./build tp d'abord")
                shutil.copytree(src, tree / "tp" / code / nb)
            else:
                pdf = OUT / code / "pdf" / f"{d['name']}.pdf"
                if not pdf.exists():
                    raise PublishError(f"out/{code}/pdf/{d['name']}.pdf manque : ./build pdf d'abord")
                (tree / "pdf" / code).mkdir(parents=True, exist_ok=True)
                shutil.copyfile(pdf, tree / "pdf" / code / pdf.name)
        if not (SITE / code / "index.html").exists():
            raise PublishError(f"render/_site/{code}/ manque : ./build site d'abord")
    shutil.copytree(SITE, tree / "site")
    if tps:
        write_binder(tree, tps)
    (tree / ".github" / "workflows").mkdir(parents=True)
    (tree / ".github" / "workflows" / "pages.yml").write_text(PAGES)
    if not LICENSE.is_file():
        raise PublishError("LICENSE.md manque à la racine du dépôt")
    shutil.copyfile(LICENSE, tree / "LICENSE.md")

    lean = ROOT / "lean" if settings.load(ROOT).lean else None
    try:
        redo = reproduce.write(tree, lean, meta, numberings(meta), status())
    except reproduce.ReproduceError as e:
        raise PublishError(str(e)) from e

    site = meta.get("site", "")
    repo = meta.get("repository", "")
    readme = [f"# {meta['title']}", "", meta.get("subtitle", "").capitalize(), "",
              status_line(), "",
              f"- **Le site** : {site}" if site else "",
              "- **Les PDF** : " + ", ".join(f"[{p}](pdf/{p})" for p in pdfs),
              "- **Les TP** (notebooks) : " + ", ".join(
                  f"[{t.name}](tp/{t.name}/{t.name}.ipynb)" for t in tps),
              f"- **Binder** : [ouvrir les TP](https://mybinder.org/v2/gh/{repo}/HEAD)"
              if repo and tps else "",
              *(f"- **{code}** : le site dans [site/{code}](site/{code}), les PDF dans "
                f"[pdf/{code}](pdf/{code}), les TP dans [tp/{code}](tp/{code})"
                for code in meta.get("translations", [])),
              *redo, "",
              *([contribute.message(repo, original), ""] if repo else []),
              contribute.words(original)["pull-requests"], "",
              "Licences : voir [LICENSE.md](LICENSE.md).", ""]
    (tree / "README.md").write_text("\n".join(line for line in readme if line is not None))
    return tree


class Solutions(HTMLParser):
    """The solutions in a page of the site, and the exercises they answer
    (render/filters/ocots/exercises.lua: answer_inline, render_exercise).

    Only the tags count: a script may name the same attribute, to look for solutions. The
    comments are read as the page: they are not displayed, but they are published.
    """

    def __init__(self, html: str) -> None:
        super().__init__()
        self.exercises: set[str] = set()
        self.found = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if name == "data-solution-of":
                self.found = True
                if value:
                    self.exercises.add(value)
            elif name == "class" and re.search(r"\bocots-solution\b", value or ""):
                self.found = True

    def handle_comment(self, data: str) -> None:
        inside = Solutions(data)
        self.exercises |= inside.exercises
        self.found |= inside.found


def check_tree(tree: Path, root: Path = ROOT) -> list[str]:
    """Ce qui ne doit jamais être publié (root : le dépôt du cours, son structure.toml et
    l'assemblage public de sa langue)."""
    errors = []
    # 1. aucune source : ni qmd, ni dossiers du dépôt privé
    for f in tree.rglob("*"):
        rel = f.relative_to(tree).as_posix()
        if f.suffix == ".qmd":
            errors.append(f"{rel} : une source .qmd")
        if rel.split("/")[0] in {"content", "views", "tools", "render", "docs", "out"}:
            errors.append(f"{rel} : un dossier du dépôt privé")
    # 2. aucun corrigé non publié : pas de PDF ni de notebook corrigé dont le TD ne publie
    #    pas les corrigés, et aucun texte de corrigé dans le site
    structure = tomllib.loads((root / "content/structure.toml").read_text())
    published = {t["id"].split(":")[1] for kind in ("td", "tp")
                 for t in structure.get(kind, []) if t.get("solutions") == "published"}
    exams_solved = {f"{t['id'].replace(':', '-')}-corrige.pdf" for t in structure.get("exam", [])
                    if t.get("status") == "published" and t.get("solutions") == "published"}
    for f in tree.rglob("*corrige*"):
        if f.name in exams_solved:
            continue
        n = re.match(r"t[dp]-(\w+?)-", f.name)
        if not n or n.group(1) not in published:
            errors.append(f"{f.relative_to(tree)} : un corrigé non publié")
    # dans le site, page par page, les corrigés des seuls exercices dont l'édition publique
    # a le corrigé (l'assemblage public de la langue du cours) : ceux des chapitres dont
    # les corrigés sont publics, et sur la page d'un TD ceux des exercices qu'il inclut
    # quand il publie ses corrigés
    numbering = json.loads((assembly_dir(root) / "numbering.json").read_text())
    bricks = numbering["bricks"]
    solved = {b["target"] for b in bricks.values() if b["kind"] == "solution"}
    expected: dict[str, set[str]] = {}
    for t in solved:
        expected.setdefault(bricks[f"solution:{t}"]["page"], set()).add(t)
    for f in numbering["files"]:
        if f.get("with_solutions"):
            expected.setdefault(f["page"], set()).update(
                x for x in f.get("exercises", {}) if x in solved)
    for f in (tree / "site").rglob("*.html"):
        solutions = Solutions(f.read_text(errors="replace"))
        unknown = solutions.found and not solutions.exercises
        extra = solutions.exercises - expected.get(f.name, set())
        if extra or unknown:
            errors.append(f"{f.relative_to(tree)} : corrigé non publié dans le site ("
                          f"{', '.join(sorted(extra)) or 'exercice inconnu'})")
    # 3. aucun examen non publié : ni page, ni PDF, ni trace dans une page ou la recherche
    errors += draft_exams(tree, structure, root)
    # 4. aucune donnée personnelle
    if settings.load(ROOT).personal_data:
        r = subprocess.run([sys.executable, str(ROOT / "tools/donnees_personnelles.py"), str(tree)],
                           capture_output=True, text=True, check=False)
        if r.returncode != 0:
            errors.append("données personnelles :\n" + r.stderr.strip())
    # 5. aucun notebook qui porte le chemin d'un dossier personnel de la machine qui l'a construit
    errors += machine_paths(tree)
    return errors


# the folder of a user, on macOS, Linux and Windows: the name of the builder is in it
HOME_FOLDER = re.compile(r"/(?:Users|home)/[^/\s\"']+|[A-Za-z]:\\+Users\\+[^\\\s\"']+")


def machine_paths(tree: Path) -> list[str]:
    """The notebooks of the tree, and those of its archives, that have in their metadata (and in
    that of their cells) the path of a home folder. It is the machine that built them, as the
    path of their kernel: it is no use to a reader, and two machines would publish two notebooks.
    The text of a cell is not looked at: a course may write such a path."""
    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, (dict, list)):
            for inner in value.values() if isinstance(value, dict) else value:
                yield from strings(inner)

    def found(where: str, text: str) -> list[str]:
        notebook = json.loads(text)
        metadata = [notebook.get("metadata", {}), *(c.get("metadata", {}) for c in notebook.get("cells", []))]
        paths = {p for s in strings(metadata) for p in HOME_FOLDER.findall(s)}
        return [f"{where} : the metadata of the notebook has a path of a home folder ({p}): it is "
                "the machine that built it" for p in sorted(paths)]

    errors = []
    for f in sorted(tree.rglob("*.ipynb")):
        errors += found(f.relative_to(tree).as_posix(), f.read_text(encoding="utf-8"))
    for f in sorted(tree.rglob("*.zip")):
        with zipfile.ZipFile(f) as z:
            for name in (n for n in z.namelist() if n.endswith(".ipynb")):
                errors += found(f"{f.relative_to(tree).as_posix()}:{name}",
                                z.read(name).decode("utf-8"))
    return errors


def draft_exams(tree: Path, structure: dict, root: Path) -> list[str]:
    """Ce qui trahit un examen gardé pour les enseignants (status différent de "published") : un
    fichier à son nom, un lien vers sa page ou ses PDF, une étiquette de ses exercices."""
    errors = []
    for t in structure.get("exam", []):
        if t.get("status") == "published":
            continue
        stem = t["id"].replace(":", "-")
        # « exam-2026-2027-s1 » n'est pas « exam-2026-2027-s1-bis », publié peut-être
        name = re.compile(re.escape(stem) + r"(?:-sujet|-corrige)?\.")
        source = root / "content" / t["file"]
        labels = {t["id"]}
        for f in source.parent.glob(f"{source.stem}*{source.suffix}"):  # ses traductions aussi
            if f == source or re.fullmatch(re.escape(source.stem) + r"\.\w+", f.stem):
                labels |= set(EXERCISE.findall(f.read_text()))
        marks = re.compile("|".join([name.pattern, *(re.escape(x) + r"(?![\w:-])"
                                                      for x in sorted(labels))]))
        for f in sorted(tree.rglob("*")):
            rel = f.relative_to(tree)
            if name.match(f.name):
                errors.append(f"{rel} : un examen non publié")
            elif f.suffix in {".html", ".json", ".xml", ".md"}:
                found = marks.search(f.read_text(errors="replace"))
                if found:
                    errors.append(f"{rel} : un examen non publié ({found.group(0)})")
    return errors


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true",
                        help="changes nothing: kept for the commands written before")
    parser.parse_args(argv)
    try:
        # first of all: whatever stops this run, no earlier tree is left to be sent
        for folder in (TREE, UNVERIFIED):
            if folder.exists():
                shutil.rmtree(folder)
        for command in ("pdf", "tp", "site"):  # the artifacts, then the site
            r = subprocess.run([str(ROOT / "build"), command], cwd=ROOT, text=True,
                               capture_output=True, check=False)
            if r.returncode != 0:
                output = (r.stdout[-2000:] + r.stderr[-2000:]).rstrip()
                if output:
                    console.rule(stream=sys.stderr)
                    console.muted(output, stream=sys.stderr)
                    console.rule(stream=sys.stderr)
                raise PublishError(f"./build {command} failed")
        if json.loads((assembly_dir() / "status.json").read_text()) is None:
            raise PublishError("no status of the version")
        tree = build_tree(UNVERIFIED)
        errors = check_tree(tree)
        if errors:
            for e in errors:
                console.error(f"{e}")
            raise PublishError("nothing to publish: the refused tree is in "
                               f"{tree.relative_to(ROOT)}/")
        tree = tree.rename(TREE)
        files = sorted(f.relative_to(tree).as_posix() for f in tree.rglob("*")
                       if f.is_file() and "site/" not in f.relative_to(tree).as_posix())
        console.ok(f"publication: {len(files)} files, and site/ -> {tree.relative_to(ROOT)}")
        for f in files:
            console.muted(f"  {f}")
    except PublishError as e:
        console.error(f"{e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
