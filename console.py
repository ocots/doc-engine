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

import os
import sys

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
