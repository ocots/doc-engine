"""What ./build tells its user: what is being built, in which language, the warnings (each
once, grouped at the end), and where the results are.

The messages are in the language of the document (content/metadata.toml), in English when
there is no translation here. A message is written in English where it is used, `tr("...")`,
and its translation is in TRANSLATIONS under that same text.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import time
from pathlib import Path

import console

LANGUAGES = {"en": {"en": "English", "fr": "French"},
             "fr": {"en": "anglais", "fr": "français"}}

TRANSLATIONS = {"fr": {
    # the parts of a build
    "PDF": "PDF",
    "PDF, teachers' edition": "PDF, édition enseignant",
    "Notebooks": "TP",
    "Notebooks, teachers' edition": "TP, édition enseignant",
    "Public site": "Site public",
    "Review site": "Site de relecture",
    "Checks": "Vérifications",
    "{todo} of {total} pages to render: {why}": "{todo} pages à refaire sur {total} : {why}",
    "{name} to render: {why}": "{name} à refaire : {why}",
    "asked by --full": "demandé par --full",
    "never built": "jamais construit",
    "page missing": "page absente",
    "engine changed": "moteur modifié",
    "style changed": "style modifié",
    "settings changed": "réglages modifiés",
    "source changed": "source modifiée",
    "resource changed": "ressource modifiée",
    "numbering, menu or references changed": "numérotation, menu ou renvois modifiés",
    "{n} pages rendered": "{n} pages refaites",
    "1 page rendered: {name}": "1 page refaite : {name}",
    "1 page, up to date": "1 page, à jour",
    "{total} pages, all up to date": "{total} pages, toutes à jour",
    "no PDF yet for its link: ./build pdf": "pas encore de PDF à lier : ./build pdf",
    "figure {name}": "figure {name}",
    # the end of a build
    "1 warning": "1 avertissement",
    "{n} warnings": "{n} avertissements",
    "Not translated into {language}:": "Sans traduction en {language} :",
    "Done in {time}": "Terminé en {time}",
    "less than 1 s": "moins de 1 s",
    "Slides": "Transparents",
    "To see the progress live: {command}": "Pour voir la progression en direct : {command}",
    "Submodules not at the pinned version: {names}":
        "Sous-modules décalés de la version épinglée : {names}",
    "To align them: git submodule update --init": "Pour les aligner : git submodule update --init",
    "The check of personal data does not run at each commit in this clone":
        "Le contrôle des données personnelles ne tourne pas à chaque commit dans ce clone",
    "To turn it on: git config core.hooksPath .githooks":
        "Pour l'activer : git config core.hooksPath .githooks",
    # serve and stop
    "the review build": "Site de relecture",
    "the site as published": "Site public",
    "{what} · {url} · Ctrl-C to stop": "{what} · {url} · Ctrl-C pour arrêter",
    "port {port} is in use (another ./build serve still running?): port {other} instead":
        "le port {port} est pris (un autre ./build serve tourne encore ?) : port {other} à la place",
    "changed: {files}": "modifié : {files}",
    "up to date ({time})": "à jour ({time})",
    "the browser shows the last good build": "le navigateur garde la dernière version correcte",
    "Stopped": "Arrêté",
    "Interrupted": "Interrompu",
    "./build serve {name} stopped (port {port} freed)":
        "./build serve {name} arrêté (port {port} libéré)",
    "no ./build serve running in this checkout": "aucun ./build serve en cours dans ce dossier",
    # test
    "style": "style",
    "every language assembled": "assemblage de chaque langue",
    "personal data": "données personnelles",
    "All checks passed: {names}": "Tout est vérifié : {names}",
    # lean
    "Lean: off in build.toml ([steps] lean)": "Lean : désactivé dans build.toml ([steps] lean)",
    "Lean: removing the copy of the packages of this checkout (shared: {path})":
        "Lean : suppression de la copie des paquets de ce dossier (partagés : {path})",
    "Lean: the packages of this checkout become the shared ones: {path}":
        "Lean : les paquets de ce dossier deviennent les paquets partagés : {path}",
    "Lean: downloading the compiled Mathlib (once)":
        "Lean : téléchargement de Mathlib compilée (une seule fois)",
    "Lean: checking the library…": "Lean : vérification de la bibliothèque…",
    "Lean: reading the statements and the axioms…": "Lean : lecture des énoncés et des axiomes…",
    "Lean: {n} declarations checked": "Lean : {n} déclarations vérifiées",
    # notebooks and Python
    "stopped Quarto's Julia server, started in {path} (removed)":
        "serveur Julia de Quarto arrêté, lancé dans {path} (supprimé)",
    "no practical work with a pyproject.toml": "aucun TP avec un pyproject.toml",
    "Python: creating the environment {name} ({packages})":
        "Python : création de l'environnement {name} ({packages})",
    "another build is running in this folder{which}: waiting for its end":
        "une autre construction est en cours dans ce dossier{which} : j'attends sa fin",
    # data, clean, prune
    "Julia is off in build.toml ([steps] julia)": "Julia est désactivé dans build.toml ([steps] julia)",
    "no experiments (code/experiments)": "aucune expérience (code/experiments)",
    "experiment: {name}": "expérience : {name}",
    # data_check
    "{file}: [check] has only rtol and atol": "{file} : [check] n'a que rtol et atol",
    "{file}: [check] {key} must be a number, zero or more (rtol: less than 1)":
        "{file} : [check] {key} doit être un nombre positif ou nul (rtol : inférieur à 1)",
    "one of the two tables is empty": "l'une des deux tables est vide",
    "the columns are {old}, the script writes {new}":
        "les colonnes sont {old}, le script écrit {new}",
    "{old} rows, the script writes {new}": "{old} lignes, le script en écrit {new}",
    "row {row}: {old} cells, the script writes {new}":
        "ligne {row} : {old} cases, le script en écrit {new}",
    "column {name}: {n} different, the most on row {row}: {old}, the script writes {new}":
        "colonne {name} : valeurs différentes : {n}, surtout à la ligne {row} : {old}, le script écrit {new}",
    "julia is not installed: the scripts of {folder} need it":
        "julia n'est pas installé : les scripts de {folder} en ont besoin",
    "{script} failed": "{script} a échoué",
    "no script writes it": "aucun script ne l'écrit",
    "a script writes it, and it is not in data/": "un script l'écrit, et il n'est pas dans data/",
    "{file}: its script writes another [check]: ./build data would change the tolerance":
        "{file} : son script écrit un autre [check] : ./build data changerait la tolérance",
    "a script changed it in the repository: it must find data/ from its own place":
        "un script l'a modifié dans le dépôt : il doit trouver data/ depuis son propre dossier",
    "the data do not match their scripts (differences: {n})":
        "les données ne correspondent pas à leurs scripts (différences : {n})",
    "1 table matches its script": "1 table correspond à son script",
    "{n} tables match their scripts": "{n} tables correspondent à leurs scripts",
    # verify
    "{older} is the older name of {new}: rename it with git mv {older} {new}":
        "{older} est l'ancien nom de {new} : le renommer avec git mv {older} {new}",
    "no checks (code/checks)": "aucune vérification (code/checks)",
    "no script of code/checks contains '{word}'": "aucun script de code/checks ne contient '{word}'",
    "{name} is not the label of a statement or a section of the course":
        "{name} n'est pas l'étiquette d'un énoncé ou d'une section du cours",
    "checks: {n} scripts": "vérifications : {n} scripts",
    "{failed} of {n} scripts of code/checks failed": "{failed} scripts de code/checks sur {n} ont échoué",
    "1 script passed": "1 script réussi",
    # phone
    "the browser did not finish: {n} of {total} pages measured":
        "le navigateur n'a pas fini : {n} pages mesurées sur {total}",
    "could not be measured ({error})": "n'a pas pu être mesurée ({error})",
    "{width} px wide, the screen is {screen}": "{width} px de large, l'écran fait {screen}",
    "reaches {right} px": "va jusqu'à {right} px",
    "no built site (render/_site): ./build site first":
        "aucun site construit (render/_site) : d'abord ./build site",
    "skipped: no browser found (CHROME: the path of Chrome)":
        "ignoré : aucun navigateur trouvé (CHROME : le chemin de Chrome)",
    "no page of render/_site contains '{word}'": "aucune page de render/_site ne contient '{word}'",
    "no page in render/_site": "aucune page dans render/_site",
    "phone: {n} pages, {width} px wide": "téléphone : {n} pages, {width} px de large",
    "{bad} of {n} pages are wider than a phone or could not be measured":
        "{bad} pages sur {n} sont plus larges qu'un téléphone ou n'ont pas pu être mesurées",
    "no page is wider than a phone ({n} pages)": "aucune page n'est plus large qu'un téléphone ({n} pages)",
    "{n} scripts passed": "{n} scripts réussis",
    "out/, the built sites and the generated pages removed":
        "out/, les sites construits et les pages générées sont supprimés",
    "no shared Lean packages": "aucun paquet Lean partagé",
    "no shared Python environments": "aucun environnement Python partagé",
    "{name}  {size} GB, unused for {days} days": "{name}  {size} Go, inutilisé depuis {days} jours",
    "removed": "supprimé",
    "would be removed": "serait supprimé",
}}


def drifted(root: Path) -> list[str]:
    """The submodules whose checkout is not at the commit that the repository pins, usually
    after a `git pull`. Empty outside git."""
    try:
        r = subprocess.run(["git", "submodule", "status"], cwd=root, capture_output=True,
                           text=True, check=False)
    except OSError:
        return []
    return [line[1:].split()[1] for line in r.stdout.splitlines() if line.startswith("+")]


def hook_is_off(root: Path) -> bool:
    """Whether the repository has a pre-commit hook, in .githooks/, that git does not run in
    this clone: git never turns a hook on by itself. False outside git and in CI."""
    hook = root / ".githooks/pre-commit"
    if not hook.is_file() or os.environ.get("CI"):
        return False
    try:
        r = subprocess.run(["git", "rev-parse", "--git-path", "hooks"], cwd=root,
                           capture_output=True, text=True, check=False)
    except OSError:
        return False
    if r.returncode != 0:
        return False
    active = root / r.stdout.rstrip("\n") / "pre-commit"
    # the same content: a worktree may run the hook of the main clone
    return not (active.is_file() and os.access(active, os.X_OK)
                and active.read_bytes() == hook.read_bytes())


class Report:
    """The messages of one command."""

    def __init__(self, language: str = "en", verbose: bool = False):
        self.language = language
        self.verbose = verbose
        self.compact = False        # serve: say nothing of a site that is already up to date
        self.heading: str | None = None  # printed with the first line under it
        self.warnings: list[dict] = []
        self.shown: list[dict] = []      # the warnings already given
        self.started = time.time()

    def tr(self, text: str, **values) -> str:
        return TRANSLATIONS.get(self.language, {}).get(text, text).format(**values)

    def language_name(self, code: str) -> str:
        return LANGUAGES.get(self.language, LANGUAGES["en"]).get(code, code)

    def duration(self, seconds: float) -> str:
        seconds = round(seconds)
        if seconds < 1:
            return self.tr("less than 1 s")
        return f"{seconds // 60} min {seconds % 60:02d} s" if seconds >= 60 else f"{seconds} s"

    def restart(self) -> None:
        """A new build in the same command (serve): only its new warnings are given."""
        self.warnings = []
        self.started = time.time()

    # ------------------------------------------------ the parts

    def part(self, title: str, language: str | None = None) -> None:
        """What is built now; `language`, a code, when there are several."""
        self.heading = self.tr(title) + (f" · {self.language_name(language)}" if language else "")
        if not self.compact:
            self._heading()

    def _heading(self) -> None:
        if self.heading:
            console.step(f"\n{self.heading}")
            self.heading = None

    def result(self, text: str, seconds: float | None = None) -> None:
        """Something is built (or checked)."""
        self._heading()
        spent = "" if seconds is None else self.duration(seconds)
        line = f"{text:<42}  " + console.paint(f"{spent:>12}", "grey") if spent else text
        print(f"  {console.paint('✓', 'green')} {line}", flush=True)

    @contextlib.contextmanager
    def working(self, text: str, total: int | None = None):
        """A long step, live on a terminal (console.progress); elsewhere, a line at its start."""
        self._heading()
        if text and not console.animated():
            self.note(text)
        with console.progress(text, total) as update:
            yield update

    def note(self, text: str) -> None:
        """A line of less importance."""
        self._heading()
        console.muted(f"  {text}")

    def detail(self, text: str) -> None:
        """Only with --verbose."""
        if self.verbose:
            self.note(text)

    # ------------------------------------------------ the warnings

    def drift(self, root: Path) -> None:
        names = drifted(root)
        if names:
            console.warning("⚠ " + self.tr("Submodules not at the pinned version: {names}",
                                           names=", ".join(names)), prefix=False)
            console.warning("  " + self.tr("To align them: git submodule update --init"),
                            prefix=False)

    def hook(self, root: Path) -> None:
        if hook_is_off(root):
            console.warning("⚠ " + self.tr("The check of personal data does not run at each "
                                           "commit in this clone"), prefix=False)
            console.warning("  " + self.tr("To turn it on: git config core.hooksPath .githooks"),
                            prefix=False)

    def warn(self, warnings: list[dict]) -> None:
        """Keep the warnings of an assembly: {text}, and for a group {untranslated, file}."""
        for w in warnings:
            if w not in self.warnings:
                self.warnings.append(w)

    def give_warnings(self, stopped: bool = False) -> None:
        """The warnings not given yet, each once, those of a same kind together. A build that
        stopped may not have found them all: those given before stay known."""
        new = [w for w in self.warnings if w not in self.shown]
        self.shown = (self.shown if stopped else []) + (new if stopped else self.warnings)
        if not new:
            return
        def line(text):
            console.warning(text, prefix=False)
        sys.stdout.flush()
        line("\n⚠ " + (self.tr("1 warning") if len(new) == 1
                       else self.tr("{n} warnings", n=len(new))))
        codes = dict.fromkeys(w["untranslated"] for w in new if w.get("untranslated"))
        for code in codes:
            line("  " + self.tr("Not translated into {language}:",
                                language=self.language_name(code)))
            for w in new:
                if w.get("untranslated") == code:
                    line(f"    {w['file']}")
        for w in new:
            if not w.get("untranslated"):
                line(f"  {w['text']}")

    # ------------------------------------------------ the end

    def done(self, results: list[tuple[str, str]]) -> None:
        """The end of a build: its warnings, its time, and where to find each result."""
        self.give_warnings()
        console.ok("\n✓ " + self.tr("Done in {time}",
                                    time=self.duration(time.time() - self.started)))
        rows = [(self.tr(what), where) for what, where in results]
        width = max((len(what) for what, _ in rows), default=0)
        for what, where in rows:
            print(f"  {what:<{width}}  {where}", flush=True)
        self.advise()

    def advise(self) -> None:
        """On a terminal without rich: how to see the progress live."""
        if console.terminal() and not console.animated():
            console.muted("\n" + self.tr("To see the progress live: {command}",
                                         command=console.install_rich()))
