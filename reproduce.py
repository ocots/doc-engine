"""What lets a reader redo the work, in the public repository (agent-rules, open-documents.md).

publish.py calls `write`, which adds to the published tree what the work has:

    lean/                       the Lean library of the repository, its sources only
    reproduce                   the script (publication/reproduce): every part, or one
    REPRODUCE.md                the page: where, what to install, the commands, what to expect
    REPRODUCE.<code>.md         the same in each translation
    reproduction/parts.txt      the parts, for the script
    reproduction/check.lean     every declaration linked to the text exists, without `sorry`
    reproduction/<tp>.jl, .py   the code of each notebook, to run it without Jupyter
    .github/ISSUE_TEMPLATE/     the issue forms, in the language of the work
    .github/workflows/reproduce.yml   ./reproduce on every publication, from a fresh clone
    .gitignore                  what these commands write

Everything comes from the assembly and from the tree already written. The one thing that cannot
be computed is what the last full run took, in content/metadata.toml, each key optional:

    [reproduce.lean]
    date = 2026-12-22
    machine = "MacBook Pro M3, 36 GB"
    time = "2 min"
    download = "500 MB"
    disk = "7 GB"

A part without it says that it was not measured. Those of Lean are taken with Lean itself
already installed, and the page says so.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
sys.path.insert(0, str(ENGINE / "assembler"))

from assembler import contribute  # noqa: E402
from assembler.lean import ADMITTED  # noqa: E402

FILES = ENGINE / "publication"
LEAN_FILES = {"lakefile.toml", "lakefile.lean", "lake-manifest.json", "lean-toolchain"}
MEASURES = ("date", "machine", "time", "download", "disk")
PARTS = ("lean", "code")
SUFFIX = {"julia": ".jl", "python": ".py"}
# What the script does with the code of a practical work whose solutions are not published: it is
# read, and nothing more (publication/reproduce runs the same commands).
LOAD = {
    "julia": "ex = Meta.parseall(read(ARGS[1], String)); "
             "bad = filter(a -> a isa Expr && a.head in (:error, :incomplete), ex.args); "
             "isempty(bad) || (foreach(println, bad); exit(1))",
    "python": "import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])",
}

WORDS = {
    "en": {
        "title": "Reproduce",
        "intro": "How to redo on your machine what this work claims: its proofs in Lean, its "
                 "computations. `./reproduce` only runs the commands below: you can do the same "
                 "by hand. Every block of commands starts from the root of this repository.",
        "all": "Everything at once",
        "all-text": "On macOS or Linux (on Windows, in WSL). The script says what it will download "
                    "and asks before starting, installs nothing on the machine, and ends with a "
                    "summary: what was reproduced, what differs, what was skipped and why.",
        "one": "One part: {parts}.",
        "lean": "The proofs in Lean", "code": "The computations",
        "where": "Where", "install": "To install", "commands": "Commands",
        "expect": "What you should get", "cost": "Time and size",
        "statement": "Statement", "declaration": "Declaration", "file": "File",
        "lines": "lines {first}–{last}",
        "lean-where": "The library is in [`lean/`](lean). Each statement linked to Lean:",
        "lean-install": "[elan](https://github.com/leanprover/elan), the version manager of Lean. "
                        "It downloads by itself the version of [`lean/lean-toolchain`]"
                        "(lean/lean-toolchain) ({lean}){mathlib}.",
        "mathlib": "; the version of Mathlib ({version}) is in [`lean/lake-manifest.json`]"
                   "(lean/lake-manifest.json)",
        "lean-expect": "`lake build` ends without an error, and [`reproduction/check.lean`]"
                       "(reproduction/check.lean) prints a line for each declaration of the table, "
                       "with the axioms it uses. It stops if one is missing, unfinished (`sorry`) "
                       "or uses an axiom other than those of Lean: {axioms}.",
        "code-where": "Each practical work has its folder, with its notebook and its versions; "
                      "`reproduction/` has the code of the notebook alone:",
        "notebook": "Notebook", "script": "Code", "versions": "Versions",
        "julia-install": "[Julia](https://julialang.org/install) {version} (`juliaup add {version}`)",
        "python-install": "Python {version} or later",
        "code-expect": "Each script runs to its end without an error. No value is compared. The "
                       "notebooks are published with what the student has to write left out, unless "
                       "their solutions are published: the script of such a practical work is not "
                       "run, but its packages are installed and its code loads, that is, it is read "
                       "without a syntax error.",
        "version": "Version {}", "development": "Development version", "after": " (after {})",
        "measured": "Measured on {date} ({machine}): {values}.",
        "machine-unknown": "machine not stated", "date-unknown": "an unknown date",
        "time": "{} in all", "download": "{} to download", "disk": "{} on the disk",
        "not-measured": "Not measured yet.",
        "lean-itself": " Lean itself was already installed: elan downloads it the first time, "
                       "in addition.",
        "limits": "What cannot be reproduced",
        "limits-text": "The PDF and the site themselves: the sources of the text are not published. "
                       "Both contain the full text.",
        "problem": "Something else?",
        "model": "model ({statement})", "counter-model": "counter-model ({statement})",
        "readme": "**Redo the proofs and the computations**: [{file}]({file})",
        "readme-lean": "**The proofs in Lean**: [lean](lean)",
    },
    "fr": {
        "title": "Reproduire",
        "intro": "Comment refaire sur votre machine ce que ce travail affirme : ses preuves en "
                 "Lean, ses calculs. `./reproduce` ne fait que lancer les commandes ci-dessous : "
                 "on peut faire la même chose à la main. Chaque bloc de commandes part de la racine "
                 "du dépôt.",
        "all": "Tout d'un coup",
        "all-text": "Sur macOS ou Linux (sous Windows, dans WSL). Le script dit ce qu'il va "
                    "télécharger et demande avant de commencer, n'installe rien sur la machine, et "
                    "finit par un bilan : ce qui est reproduit, ce qui diffère, ce qui n'a pas été "
                    "fait et pourquoi.",
        "one": "Une seule partie : {parts}.",
        "lean": "Les preuves en Lean", "code": "Les calculs",
        "where": "Où", "install": "À installer", "commands": "Commandes",
        "expect": "Ce qu'on doit obtenir", "cost": "Durée et taille",
        "statement": "Énoncé", "declaration": "Déclaration", "file": "Fichier",
        "lines": "lignes {first} à {last}",
        "lean-where": "La bibliothèque est dans [`lean/`](lean). Chaque énoncé lié à Lean :",
        "lean-install": "[elan](https://github.com/leanprover/elan), le gestionnaire de versions de "
                        "Lean. Il télécharge lui-même la version de [`lean/lean-toolchain`]"
                        "(lean/lean-toolchain) ({lean}){mathlib}.",
        "mathlib": " ; la version de Mathlib ({version}) est dans [`lean/lake-manifest.json`]"
                   "(lean/lake-manifest.json)",
        "lean-expect": "`lake build` se termine sans erreur, et [`reproduction/check.lean`]"
                       "(reproduction/check.lean) affiche une ligne par déclaration du tableau, avec "
                       "les axiomes qu'elle utilise. Il s'arrête si l'une manque, n'est pas finie "
                       "(`sorry`) ou utilise un autre axiome que ceux de Lean : {axioms}.",
        "code-where": "Chaque TP a son dossier, avec son notebook et ses versions ; "
                      "`reproduction/` contient le code du notebook seul :",
        "notebook": "Notebook", "script": "Code", "versions": "Versions",
        "julia-install": "[Julia](https://julialang.org/install) {version} (`juliaup add {version}`)",
        "python-install": "Python {version} ou plus récent",
        "code-expect": "Chaque script va jusqu'au bout sans erreur. Aucune valeur n'est comparée. "
                       "Les notebooks sont publiés sans ce que l'étudiant doit écrire, sauf si leurs "
                       "corrigés sont publiés : le script d'un tel TP n'est pas exécuté, mais ses "
                       "paquets s'installent et son code se charge, c'est-à-dire qu'il se lit sans "
                       "erreur de syntaxe.",
        "version": "Version {}", "development": "Version de développement", "after": " (après {})",
        "measured": "Mesuré le {date} ({machine}) : {values}.",
        "machine-unknown": "machine non précisée", "date-unknown": "date inconnue",
        "time": "{} en tout", "download": "{} à télécharger", "disk": "{} sur le disque",
        "not-measured": "Pas encore mesuré.",
        "lean-itself": " Lean lui-même était déjà installé : elan le télécharge la première fois, "
                       "en plus.",
        "limits": "Ce qu'on ne peut pas reproduire",
        "limits-text": "Le PDF et le site eux-mêmes : les sources du texte ne sont pas publiées. Le "
                       "texte est en entier dans les deux.",
        "problem": "Autre chose ?",
        "model": "modèle ({statement})", "counter-model": "contre-modèle ({statement})",
        "readme": "**Refaire les preuves et les calculs** : [{file}]({file})",
        "readme-lean": "**Les preuves en Lean** : [lean](lean)",
    },
}

CHECK = """/-
Generated by ocots/doc-engine (reproduce.py). Every declaration that the text links to exists, is
proved to the end, and uses no axiom other than those of Lean. From the folder lean/, once the
library is built: lake env lean ../reproduction/check.lean
-/
import Lean
{imports}

open Lean Elab Command

def linkedToTheText : List String := [
{names}
]

def admitted : List Name := [{axioms}]

run_cmd do
  for s in linkedToTheText do
    let n := s.toName
    unless (← getEnv).contains n do
      throwError "{{s}}: this declaration does not exist"
    let axioms := (← liftCoreM (collectAxioms n)).toList
    unless axioms.all admitted.contains do
      throwError "{{s}}: uses {{axioms.filter (!admitted.contains ·)}}"
    logInfo m!"{{s}}: complete, axioms {{axioms}}"
"""

WORKFLOW = """# ./reproduce, from a fresh clone of what is published: generated by ocots/doc-engine.
name: Reproduce

on:
  pull_request: {{}}
  push:
    branches: [main]
  workflow_dispatch: {{}}

permissions:
  contents: read

jobs:
  reproduce:
    runs-on: ubuntu-latest
    timeout-minutes: 60
    steps:
      - uses: actions/checkout@v4
{steps}      - run: ./reproduce --yes --strict
"""

SETUP = {
    # elan only: the script downloads Mathlib itself, as a reader does
    "lean": """      - uses: leanprover/lean-action@v1
        with:
          lake-package-directory: lean
          auto-config: false
          use-mathlib-cache: false
          use-github-cache: false
""",
    "julia": """      - uses: julia-actions/setup-julia@v2
        with:
          version: "{version}"
""",
    "python": """      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
""",
}


class ReproduceError(ValueError):
    pass


def words(language: str) -> dict:
    return WORDS.get(language, WORDS["en"])


def measures(meta: dict) -> dict[str, dict]:
    """[reproduce.<part>] of content/metadata.toml, checked."""
    given = meta.get("reproduce", {})
    for part, values in given.items():
        if part not in PARTS or not isinstance(values, dict):
            raise ReproduceError(f"content/metadata.toml: [reproduce] {part}: the parts are "
                                 f"{', '.join(PARTS)}")
        unknown = sorted(set(values) - set(MEASURES))
        if unknown:
            raise ReproduceError(f"content/metadata.toml: [reproduce.{part}] unknown: "
                                 f"{', '.join(unknown)} (known: {', '.join(MEASURES)})")
    return given


def copy_lean(source: Path, target: Path) -> None:
    """The sources of the Lean library: its .lean files and its pinned versions, nothing else
    (its README is written for the private repository)."""
    for f in sorted(source.rglob("*")):
        rel = f.relative_to(source)
        if f.is_file() and ".lake" not in rel.parts and (
                f.suffix == ".lean" or rel.as_posix() in LEAN_FILES):
            (target / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, target / rel)


def linked(numbering: dict) -> list[dict]:
    """The statements linked to Lean, in the order of the text: name, number, title,
    declarations, and the statement of a model."""
    entries, out = numbering["entries"], []

    def name(label: str) -> str:
        e = entries.get(label)
        return f"{e['name']} {e['number']}" if e else ""
    for label, b in numbering["bricks"].items():
        if b.get("lean"):
            out.append({"name": name(label), "title": b.get("title", ""),
                        "of": name(b["of"]) if b.get("of") else "", "drops": bool(b.get("drops")),
                        "declarations": b["lean"]["declarations"]})
    return out


def check_file(statements: list[dict]) -> str:
    declarations = {d["name"]: d["module"] for s in statements for d in s["declarations"]}
    return CHECK.format(imports="\n".join(f"import {m}" for m in sorted(set(declarations.values()))),
                        names=",\n".join(f"  {json.dumps(n, ensure_ascii=False)}"
                                         for n in declarations),
                        axioms=", ".join(f"``{a}" for a in ADMITTED))


def code_cells(notebook: Path) -> str:
    """The code of a notebook, its cells one after the other."""
    cells = json.loads(notebook.read_text())["cells"]
    sources = ["".join(c["source"]).rstrip() for c in cells if c["cell_type"] == "code"]
    return "\n\n".join(s for s in sources if s) + "\n"


def with_solutions(numbering: dict) -> dict[str, bool]:
    """For each practical work of the edition, by the name of its pages (tp-1, tp-1-julia), whether
    the edition has its solutions. The code of the others has what the student has to write."""
    return {Path(page).stem: f["with_solutions"] for f in numbering.get("files", [])
            if f["kind"] == "tp" for page in [f["page"], *f.get("programming-pages", {}).values()]}


def computations(tree: Path, julia: str, solved: dict[str, bool] | None = None) -> list[dict]:
    """The notebooks of the tree (tp/<name>/<name>.ipynb), in the language of the work: the
    translations have the same code. A notebook is run, unless `solved` says that its solutions are
    not published: the script only reads it."""
    solved = solved or {}
    out = []
    for nb in sorted((tree / "tp").glob("*/*.ipynb")):
        name = nb.stem
        if nb.parent.name != name:
            continue
        python = json.loads(nb.read_text())["metadata"].get("kernelspec", {}).get(
            "language", "julia") == "python"
        version = julia
        if python:
            project = nb.parent / "pyproject.toml"
            found = re.search(r'requires-python\s*=\s*">=\s*([\d.]+)"',
                              project.read_text() if project.exists() else "")
            version = found.group(1) if found else "3.9"
        out.append({"name": name, "language": "python" if python else "julia", "version": version,
                    "run": solved.get(name, True)})
    return out


def lean_versions(tree: Path) -> tuple[str, str]:
    """The versions of Lean and of Mathlib ("" without it)."""
    manifest = json.loads((tree / "lean/lake-manifest.json").read_text())
    mathlib = next((p.get("inputRev") or p["rev"] for p in manifest["packages"]
                    if p["name"] == "mathlib"), "")
    return (tree / "lean/lean-toolchain").read_text().strip().split(":")[-1], mathlib


def cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def table(head: list[str], rows: list[list[str]]) -> list[str]:
    return [f"| {' | '.join(row)} |" for row in (head, ["---"] * len(head), *rows)] + [""]


def version(status: dict | None, w: dict) -> str:
    """The version of the work, in one line (status.json of the assembly)."""
    if not status:
        return ""
    name = w["version"].format(status["version"]) if status.get("version") else \
        w["development"] + (w["after"].format(status["after"]) if status.get("after") else "")
    return f"**{name}**"


def cost(measured: dict | None, w: dict) -> str:
    values = [w[k].format(measured[k]) for k in ("time", "download", "disk") if k in measured] \
        if measured else []
    if not values:
        return w["not-measured"]
    return w["measured"].format(date=measured.get("date", w["date-unknown"]),
                                machine=measured.get("machine", w["machine-unknown"]),
                                values=", ".join(values))


def commands(lines: list[str]) -> list[str]:
    return ["```bash", *lines, "```", ""]


def lean_part(tree: Path, statements: list[dict], measured: dict | None, w: dict) -> list[str]:
    lean, mathlib = lean_versions(tree)
    rows = []
    for s in statements:
        what = " — ".join(x for x in (
            s["name"], w["counter-model" if s["drops"] else "model"].format(statement=s["of"])
            if s["of"] else "", s["title"]) if x)
        for d in s["declarations"]:
            rows.append([cell(what), f"`{d['name']}`",
                         f"[`{d['file']}`]({d['file']}#L{d['first']}-L{d['last']})"])
    return [f"## {w['lean']}", "", f"**{w['where']}.** {w['lean-where']}", "",
            *table([w["statement"], w["declaration"], w["file"]], rows),
            f"**{w['install']}.** " + w["lean-install"].format(
                lean=lean, mathlib=w["mathlib"].format(version=mathlib) if mathlib else ""), "",
            f"**{w['commands']}.**", "",
            *commands(["cd lean", *(["lake exe cache get"] if mathlib else []), "lake build",
                       "lake env lean ../reproduction/check.lean"]),
            f"**{w['expect']}.** " + w["lean-expect"].format(
                axioms=", ".join(f"`{a}`" for a in ADMITTED)), "",
            f"**{w['cost']}.** {cost(measured, w)}" + (w["lean-itself"] if measured else ""), ""]


def code_part(tree: Path, notebooks: list[dict], measured: dict | None, w: dict) -> list[str]:
    rows, lines, tools = [], [], []
    for n in notebooks:
        name, folder = n["name"], f"tp/{n['name']}"
        script = f"reproduction/{name}{SUFFIX[n['language']]}"
        pins = [f for f in ("Manifest.toml", "requirements.txt") if (tree / folder / f).exists()]
        rows.append([f"[{name}]({folder}/{name}.ipynb)", f"[`{script}`]({script})",
                     ", ".join(f"[`{p}`]({folder}/{p})" for p in pins)])
        tool = w[f"{n['language']}-install"].format(version=n["version"])
        tools += [tool] if tool not in tools else []
        if n["language"] == "julia":
            julia = f"julia +{n['version']} --project={folder}"
            lines += [f"{julia} -e 'using Pkg; Pkg.instantiate()'",
                      f"{julia} {script}" if n["run"] else f"{julia} -e '{LOAD['julia']}' {script}"]
        else:
            env = f"reproduction/.venv/{name}"
            lines += [f"python3 -m venv {env}",
                      *([f"{env}/bin/python -m pip install -r {folder}/requirements.txt"]
                        if "requirements.txt" in pins else []),
                      f"{env}/bin/python {script}" if n["run"]
                      else f"{env}/bin/python -c '{LOAD['python']}' {script}"]
    return [f"## {w['code']}", "", f"**{w['where']}.** {w['code-where']}", "",
            *table([w["notebook"], w["script"], w["versions"]], rows),
            f"**{w['install']}.** {', '.join(tools)}.", "", f"**{w['commands']}.**", "",
            *commands(lines), f"**{w['expect']}.** {w['code-expect']}", "",
            f"**{w['cost']}.** {cost(measured, w)}", ""]


def write(tree: Path, lean: Path | None, meta: dict, numberings: dict[str, dict],
          status: dict | None) -> list[str]:
    """Add to the tree what lets a reader redo the work, and return the lines of the README
    about it. `lean` is the library of the repository, None without one; `numberings` has the
    numbering.json of each language, that of the work first; `status` is its status.json."""
    original = next(iter(numberings))
    repository = meta.get("repository", "")
    measured = measures(meta)
    folder = tree / "reproduction"
    parts, setup = [], []
    statements = {code: linked(n) for code, n in numberings.items()} if lean else {}
    has_lean = bool(statements.get(original))
    if has_lean:
        copy_lean(lean, tree / "lean")
        folder.mkdir()
        (folder / "check.lean").write_text(check_file(statements[original]))
        mathlib = lean_versions(tree)[1]
        size = measured.get("lean", {}).get("download")
        parts.append(["lean", "mathlib" if mathlib else "-",
                      f"Mathlib {mathlib}" + (f" ({size})" if size else "") if mathlib else "-"])
        setup.append(SETUP["lean"])
    notebooks = computations(tree, meta.get("julia", "1"), with_solutions(numberings[original]))
    for n in notebooks:
        folder.mkdir(exist_ok=True)
        (folder / f"{n['name']}{SUFFIX[n['language']]}").write_text(
            code_cells(tree / "tp" / n["name"] / f"{n['name']}.ipynb"))
        parts.append(["code", n["language"], n["name"], n["version"],
                      "run" if n["run"] else "load"])
    for language in sorted({n["language"] for n in notebooks}):
        setup.append(SETUP[language].format(version=meta.get("julia", "1")))
    if repository:
        write_forms(tree, original, has_lean, bool(parts))
    if not parts:
        return []
    (folder / "parts.txt").write_text(
        "# Generated by ocots/doc-engine (reproduce.py), read by ../reproduce.\n"
        + "".join("\t".join(p) + "\n" for p in parts))
    shutil.copy(FILES / "reproduce", tree / "reproduce")
    (tree / "reproduce").chmod(0o755)
    (tree / ".gitignore").write_text(".lake/\n.venv/\n")
    workflows = tree / ".github/workflows"
    workflows.mkdir(parents=True, exist_ok=True)
    (workflows / "reproduce.yml").write_text(WORKFLOW.format(steps="".join(setup)))
    for code in numberings:
        w = words(code)
        names = list(dict.fromkeys(p[0] for p in parts))
        page = [f"# {w['title']}", "", w["intro"], "", *([version(status, w), ""] if status else []),
                f"## {w['all']}", "", *commands(["./reproduce"]), w["all-text"], "",
                *([w["one"].format(parts=", ".join(f"`./reproduce {n}`" for n in names)), ""]
                  if len(names) > 1 else []),
                *(lean_part(tree, statements[code], measured.get("lean"), w) if has_lean else []),
                *(code_part(tree, notebooks, measured.get("code"), w) if notebooks else []),
                f"## {w['limits']}", "", w["limits-text"], "",
                *([f"## {w['problem']}", "", contribute.message(repository, code), ""]
                  if repository else [])]
        (tree / contribute.reproduce_file(code, original)).write_text("\n".join(page))
    w = words(original)
    return [*([f"- {w['readme-lean']}"] if has_lean else []),
            "- " + w["readme"].format(file=contribute.reproduce_file(original, original))]


def write_forms(tree: Path, language: str, lean: bool, reproducible: bool) -> None:
    """The issue forms, in the language of the work (CTB2), without those about what it has not."""
    source = FILES / "issues" / (language if language in WORDS else "en")
    target = tree / ".github/ISSUE_TEMPLATE"
    target.mkdir(parents=True)
    for f in sorted(source.glob("*.yml")):
        if ("lean" in f.stem and not lean) or ("reproduction" in f.stem and not reproducible):
            continue
        shutil.copyfile(f, target / f.name)
    (target / "config.yml").write_text("blank_issues_enabled: true\n")
