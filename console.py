"""Couleurs des messages des outils de build (./build, ./publish, l'assembleur, la
vérification des données personnelles), sans dépendance.

Les couleurs (codes ANSI) ne sont imprimées que si la sortie est un terminal ; les tests
et la CI reçoivent donc un texte brut, et aucun code ne pollue un log. Trois variables
d'environnement règlent les exceptions :

- `NO_COLOR` non vide désactive la couleur, même si `CLICOLOR_FORCE` est posée ;
- `TERM=dumb` désactive la couleur, même sur un terminal ou avec `CLICOLOR_FORCE` ;
- `CLICOLOR_FORCE` force la couleur, même hors terminal, quand sa valeur n'est ni vide
  ni `0` ; `CLICOLOR_FORCE=0` désactive la couleur.
"""

from __future__ import annotations

import contextlib
import functools
import importlib
import os
import sys
import sysconfig
from collections.abc import Callable, Iterator
from pathlib import Path

_COLORS = {
    "bold": "\033[1m",
    "red": "\033[31m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "cyan": "\033[36m",
    "grey": "\033[90m",
    "reset": "\033[0m",
}


def enabled(stream=None) -> bool:
    """La coloration est-elle active pour la sortie donnée (stdout par défaut) ?"""
    stream = sys.stdout if stream is None else stream
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("TERM") == "dumb":
        return False
    force = os.environ.get("CLICOLOR_FORCE")
    if force == "0":
        return False
    if force not in (None, ""):
        return True
    return bool(getattr(stream, "isatty", lambda: False)())


def disable() -> None:
    """Désactive la couleur ici et dans les processus enfants qui héritent de
    l'environnement (`NO_COLOR`)."""
    os.environ["NO_COLOR"] = "1"


def paint(text: str, *tags: str, stream=None) -> str:
    """Entoure *text* de codes d'ouverture et de fermeture, si la coloration est active."""
    stream = sys.stdout if stream is None else stream
    if not tags or not enabled(stream):
        return text
    return "".join(_COLORS[t] for t in tags) + text + _COLORS["reset"]


def _level(label: str, text: str, prefix: bool) -> str:
    """Le préfixe normalisé d'un niveau (`INFO: `…) ; une ligne de suite s'en passe."""
    return f"{label}: {text}" if prefix else text


def info(text: str, stream=None, prefix: bool = True) -> None:
    stream = sys.stdout if stream is None else stream
    print(paint(_level("INFO", text, prefix), "cyan", stream=stream), file=stream, flush=True)


def ok(text: str, stream=None) -> None:
    stream = sys.stdout if stream is None else stream
    print(paint(text, "green", stream=stream), file=stream, flush=True)


def step(text: str, stream=None) -> None:
    stream = sys.stdout if stream is None else stream
    print(paint(text, "bold", stream=stream), file=stream, flush=True)


def muted(text: str, stream=None) -> None:
    stream = sys.stdout if stream is None else stream
    print(paint(text, "grey", stream=stream), file=stream, flush=True)


def rule(stream=None) -> None:
    """Un séparateur visuel court, pour encadrer une section d'un journal."""
    muted("---", stream=stream)


def warning(text: str, stream=None, prefix: bool = True) -> None:
    stream = sys.stderr if stream is None else stream
    print(paint(_level("WARNING", text, prefix), "yellow", stream=stream), file=stream,
          flush=True)


def error(text: str, stream=None, prefix: bool = True) -> None:
    stream = sys.stderr if stream is None else stream
    print(paint(_level("ERROR", text, prefix), "bold", "red", stream=stream), file=stream,
          flush=True)


# ---------------------------------------------------------------- the live progress

def terminal() -> bool:
    """Is stdout a terminal where a line can be rewritten?"""
    return sys.stdout.isatty() and os.environ.get("TERM") != "dumb"


@functools.cache
def has_rich() -> bool:
    """rich is optional, and read only when a terminal needs it: the assembler and the checks,
    run many times by a build, load this module too."""
    try:
        importlib.import_module("rich.progress")
    except ImportError:
        return False
    return True


def animated() -> bool:
    return terminal() and has_rich()


_running = None  # the live line, if any


def end_progress() -> None:
    """Erase the live line now, to print a log as it is: above that line, rich would cut the
    long ones at the width of the terminal."""
    if _running:
        _running.stop()


def install_rich() -> str:
    """The command that installs rich for the Python that runs ./build. A Python managed by the
    system (Homebrew, Debian) refuses a plain `pip install` (PEP 668)."""
    managed = (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").exists()
    return (f"{sys.executable} -m pip install "
            f"{'--user --break-system-packages ' if managed else ''}rich")


@contextlib.contextmanager
def progress(text: str, total: int | None = None) -> Iterator[Callable[[str, int], None]]:
    """A line that lives while a long step runs, and is erased at its end: what is being done,
    how far it is (with a `total`) and since when. Gives the function that changes it,
    `update(text, done)`. Without rich or a terminal, nothing is printed.

    Only for steps whose output is captured: a tool that writes on the terminal by itself
    would break the line. What this process prints meanwhile goes above it."""
    if not animated():
        yield lambda text, done=0: None
        return
    global _running
    rich_console = importlib.import_module("rich.console")
    rich_progress = importlib.import_module("rich.progress")
    columns = [rich_progress.TextColumn(" "), rich_progress.SpinnerColumn(style="cyan")]
    if total:
        columns += [rich_progress.BarColumn(bar_width=20), rich_progress.MofNCompleteColumn()]
    # the text last: the rest does not move when it changes
    columns += [rich_progress.TimeElapsedColumn(),
                rich_progress.TextColumn("{task.description}", markup=False)]
    with rich_progress.Progress(*columns, console=rich_console.Console(highlight=False),
                                transient=True) as bar:
        task = bar.add_task(text, total=total)
        _running = bar
        try:
            yield lambda text, done=0: bar.update(task, description=text, completed=done)
        finally:
            _running = None
