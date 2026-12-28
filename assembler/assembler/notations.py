"""The page of notations of the PDF, generated from content/notations.toml.

The file is the single source of the page: ordered entries, the symbol (LaTeX, without
the dollars), its group and its description in every language of the course. The page of
the site has the same source (resources.py).
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any


class NotationError(ValueError):
    """An invalid content/notations.toml."""


def _error(path: Path, index: int, message: str) -> NotationError:
    return NotationError(f"{path}: entrée {index}: {message}")


def _localized(value: Any, key: str, path: Path, index: int, language: str) -> str:
    if not isinstance(value, dict) or not isinstance(value.get(language), str) \
            or not value[language].strip():
        raise _error(path, index, f"{key}.{language} must be a non-empty string")
    return value[language].strip()


def load(path: Path, language: str) -> list[dict]:
    """The ordered entries of `path` in `language`; every invalid entry is refused."""
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise NotationError(f"{path}: invalid TOML: {e}") from e
    rows = data.get("notation", [])
    if not isinstance(rows, list):
        raise NotationError(f"{path}: notation must be an array of tables")
    entries = []
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise _error(path, i, "a notation must be a table")
        symbol = row.get("symbol")
        if not isinstance(symbol, str) or not symbol.strip():
            raise _error(path, i, "symbol must be a non-empty string")
        entry = {
            "symbol": symbol.strip(),
            "group": _localized(row.get("group"), "group", path, i, language),
            "description": _localized(row.get("description"), "description", path, i, language),
        }
        if entry["description"].count("$") % 2:
            raise _error(path, i, "the $ of the description must be balanced")
        entries.append(entry)
    return entries


_ESCAPES = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def escape_text(text: str) -> str:
    """Plain text as LaTeX; the math segments of a description are not escaped here."""
    return "".join(_ESCAPES.get(c, c) for c in text)


def latex_text(text: str) -> str:
    """A description: plain text outside the dollars, LaTeX mathematics inside them."""
    parts = text.split("$")
    return "".join("$" + part + "$" if i % 2 else escape_text(part)
                   for i, part in enumerate(parts))


def latex(entries: list[dict], title: str, intro: str = "") -> str:
    """The LaTeX page, in the shape of the notation pages of the author's books."""
    if not entries:
        return ""
    heading = escape_text(title)
    lines = [
        f"\\chapter*{{{heading}}}%",
        f"\\addcontentsline{{toc}}{{chapter}}{{{heading}}}%",
        "\\adjustmtc% compense le slot minitoc alloué à cette entrée",
        f"\\markboth{{{heading}}}{{{heading}}}%",
        "",
    ]
    if intro:
        lines += [latex_text(intro), ""]
    lines += [
        "\\medskip",
        "\\newcommand{\\notarow}[2]{#1 & #2 \\\\[0.35em]}",
        "% Mêmes colonnes dans tous les tableaux : la colonne de gauche a la largeur",
        "% de la plus longue notation, la description prend le reste de la ligne.",
        "\\newlength{\\notagauche}",
        "\\newlength{\\notacourante}",
        "\\setlength{\\notagauche}{0pt}",
        "\\newcommand{\\notamesure}[1]{\\settowidth{\\notacourante}{$#1$}"
        "\\ifdim\\notacourante>\\notagauche\\setlength{\\notagauche}{\\notacourante}\\fi}",
    ]
    symbols = dict.fromkeys(e["symbol"] for e in entries)
    lines += ["\\notamesure{" + symbol + "}" for symbol in symbols]
    lines += [
        "\\newcolumntype{N}{@{}>{$}p{\\notagauche}<{$}@{\\hspace{2em}}"
        ">{\\raggedright\\arraybackslash}p{\\dimexpr\\linewidth-\\parindent-\\notagauche-2em\\relax}@{}}",
        "% in a group: the tables of the rest of the PDF keep their own layout",
        "\\begingroup",
        "\\renewcommand{\\arraystretch}{1.1}",
        "\\setlength{\\LTleft}{\\parindent}\\setlength{\\LTright}{0pt plus 1fill}",
        "\\setlength{\\LTpre}{0.4\\baselineskip}\\setlength{\\LTpost}{0.8\\baselineskip}",
        "",
    ]
    groups: dict[str, list[dict]] = {}
    for entry in entries:
        groups.setdefault(entry["group"], []).append(entry)
    for group, rows in groups.items():
        lines += [f"\\paragraph*{{{escape_text(group)}.}}", "\\begin{longtable}{N}"]
        lines += [f"\\notarow{{{row['symbol']}}}{{{latex_text(row['description'])}}}" for row in rows]
        lines += ["\\end{longtable}", ""]
    lines += ["\\endgroup", ""]
    return "\n".join(lines)


def write_notations(root: Path, render: Path, language: str, title: str, intro: str = "") -> bool:
    """Write render/generated/notations.tex from content/notations.toml; remove the stale
    generated file when the source is absent. Return whether the page exists."""
    source = root / "content/notations.toml"
    target = render / "generated/notations.tex"
    if not source.exists():
        target.unlink(missing_ok=True)
        return False
    entries = load(source, language)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(latex(entries, title, intro))
    return bool(entries)
