#!/usr/bin/env python3
"""Aucune donnée personnelle d'étudiant dans git (ocourses/.github#2, § 5).

Refuse :
  - les types de fichiers des listes et des notes : *.csv, *.tsv, *.xlsx, *.xls, *.ods,
    hors de la liste blanche ;
  - les chemins des données de l'année : un dossier prive/, notes/, emargement/ ou rendus/ ;
  - les contenus qui ressemblent à une liste d'étudiants : une ligne d'en-tête avec un nom
    et un prénom (ou une note, un numéro étudiant), une adresse électronique hors des
    domaines admis, un numéro étudiant.

Usage :
  tools/donnees_personnelles.py              les fichiers suivis par git (CI)
  tools/donnees_personnelles.py --staged     les fichiers indexés (hook pre-commit)
  tools/donnees_personnelles.py <chemin>...  ces fichiers ou dossiers (tests)

La liste blanche et les domaines admis sont dans .donnees-personnelles.toml, à la racine
du dépôt. Sortie 1 si un fichier est refusé, 0 sinon.

Un contrôle ne prouve pas l'absence de données personnelles : il arrête les cas
courants. La règle reste celle d'AGENTS.md : en cas de doute, ne pas committer.
"""

from __future__ import annotations

import fnmatch
import re
import subprocess
import sys
import tomllib
import unicodedata
from pathlib import Path

import console

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".donnees-personnelles.toml"

EXTENSIONS = {".csv", ".tsv", ".xlsx", ".xls", ".ods"}
FOLDERS = {"prive", "notes", "emargement", "rendus"}
TEXT = {".md", ".qmd", ".tex", ".txt", ".csv", ".tsv", ".jl", ".py", ".toml", ".yml",
        ".yaml", ".json", ".ipynb", ".bib", ".html"}

# un domaine finit par des lettres : `action@v0.6.0` n'est pas une adresse
EMAIL = re.compile(r"[\w.+-]+@((?:[\w-]+\.)+[A-Za-z]{2,})\b")
STUDENT_ID = re.compile(r"(?<![\w.])2\d{7}(?![\w.])")  # numéro étudiant : 8 chiffres
# En-tête d'une liste : des cellules entières, un nom et un prénom, ou un nom et une note,
# un numéro, un émargement (pas des mots dans une phrase qui décrit la règle).
NAME = re.compile(r"noms?( de famille)?")
FIRST_NAME = re.compile(r"prenoms?")
LIST_COLUMN = re.compile(r"(notes?([ _].*)?|numeros?[ _]etudiants?|emargement|presents?|"
                         r"presence|groupes?)")
SEPARATORS = re.compile(r"[,;\t|]")


def header_of_list(low: str) -> bool:
    cells = [c.strip(" *_`") for c in SEPARATORS.split(low)]
    has = lambda pattern: any(pattern.fullmatch(c) for c in cells)  # noqa: E731
    return has(NAME) and (has(FIRST_NAME) or has(LIST_COLUMN))


def plain(text: str) -> str:
    """En minuscules, sans accents : « Prénom » et « prenom » se lisent pareil."""
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def load_config() -> dict:
    if CONFIG.exists():
        return tomllib.loads(CONFIG.read_text())
    return {}


def allowed(path: str, config: dict) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in config.get("autorises", []))


def faults_of(path: str, data: bytes | None, config: dict) -> list[str]:
    """Les raisons de refuser ce fichier (chemin relatif au dépôt, son contenu)."""
    if allowed(path, config):
        return []
    p = Path(path)
    faults = []
    folders = [d for d in p.parts[:-1] if plain(d) in FOLDERS]
    if folders:
        faults.append(f"dossier {folders[0]}/ : données de l'année, hors de git")
    if p.suffix.lower() in EXTENSIONS:
        faults.append(f"fichier {p.suffix} : liste ou tableau de notes")
    if data is None or p.suffix.lower() not in TEXT:
        return faults
    text = data.decode("utf-8", errors="replace")
    domains = {d.lower() for d in config.get("domaines", [])}
    for n, line in enumerate(text.splitlines(), 1):
        low = plain(line)
        tabular = len(SEPARATORS.findall(line)) >= 2
        if tabular and header_of_list(low):
            faults.append(f"ligne {n} : en-tête d'une liste nominative")
        for m in EMAIL.finditer(line):
            if m.group(1).lower() not in domains:
                # sans l'adresse : le message finit dans les journaux de la CI
                faults.append(f"ligne {n} : adresse électronique (domaine {m.group(1)})")
        if tabular and STUDENT_ID.search(line):
            faults.append(f"ligne {n} : numéro étudiant")
    return faults


def git(*args: str) -> list[str]:
    out = subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True,
                         text=True).stdout
    return [line for line in out.split("\0") if line]


def targets(argv: list[str]) -> list[tuple[str, bytes | None]]:
    """(chemin, contenu) des fichiers à contrôler."""
    if argv and argv[0] == "--staged":
        out = []
        for path in git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"):
            blob = subprocess.run(["git", "-C", str(ROOT), "show", f":{path}"],
                                  capture_output=True, check=False).stdout
            out.append((path, blob))
        return out
    if not argv:
        return [(p, (ROOT / p).read_bytes() if (ROOT / p).is_file() else None)
                for p in git("ls-files", "-z")]
    out = []
    for arg in argv:
        a = Path(arg)
        files = sorted(f for f in a.rglob("*") if f.is_file()) if a.is_dir() else [a]
        for f in files:
            out.append((f.as_posix(), f.read_bytes()))
    return out


def main(argv: list[str]) -> int:
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    config = load_config()
    refused = 0
    for path, data in targets(argv):
        faults = faults_of(path, data, config)
        if faults:
            refused += 1
            console.error(f"{path}")
            for f in faults[:5]:
                console.error(f"  {f}", prefix=False)
            if len(faults) > 5:
                console.error(f"  … et {len(faults) - 5} autres", prefix=False)
    if refused:
        print(file=sys.stderr)
        console.error(f"données personnelles : {refused} fichier(s) refusé(s). Ne pas les committer ; "
                      "en cas de faux positif, ajouter le chemin à .donnees-personnelles.toml "
                      "(autorises), avec la raison.")
        return 1
    console.ok("données personnelles : rien de suspect")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
