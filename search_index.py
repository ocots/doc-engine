"""Ce que le cours ajoute à l'index de recherche du site (search.json de Quarto).

Quarto indexe les pages et leurs sections. Après chaque build du site, `update` lit
numbering.json et ajoute une entrée par énoncé numéroté (« Théorème 1.3.2 — Limite monotone »)
et une par renvoi de l'index du cours (« Suite bornée — Proposition 1.1.3 »), avec un lien vers
son ancre. Elles remplacent exactement celles du build précédent (marquées par leur objectID).

Chaque entrée d'une page du cours reçoit aussi deux champs, que lit
render/assets/search-groups.html pour classer, grouper et filtrer les résultats :
- support : {"label": "TD", "order": 1}, pour Cours, TD, TP et Examen ;
- rank : 0, la définition d'une notion de l'index ; 1, un usage ; 2, un énoncé ; sans rang, le
  texte. Son titre dit aussi son support : « TD 1 — Suites réelles ».
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "assembler"))
from assembler.conventions import BOXES  # noqa: E402  les blocs numérotés à lire

OBJECT_PREFIX = "ocots-statement:"
INDEX_PREFIX = "ocots-index:"
MACROS = re.compile(r"^\s*\\\[\s*(?:\\(?:new|renew|provide)command.*?)\\\]\s*", re.S)
DEFINITION, USAGE, STATEMENT = 0, 1, 2  # le rang d'une entrée


def _hidden(words: str) -> str:
    """Des mots trouvés par la recherche sans être affichés : Quarto n'a pas de champ de
    mots-clés. En tête du texte : l'extrait d'un résultat commence au mot trouvé quand il est
    loin du début, et perdrait la balise ouvrante d'un span placé plus loin."""
    return f"<span hidden>{html.escape(words, quote=False)}</span>" if words else ""


def alias(name: str, title: str, template: str) -> str:
    """Une paraphrase de l'énoncé pour la correspondance contiguë de Fuse.js :
    « théorème de limite monotone ». Le gabarit est celui de la langue (lang.py,
    search-alias)."""
    if not title or not template:
        return ""
    return template.format(name=name.lower(), title=title[:1].lower() + title[1:])


def entries(assembly: Path) -> list[dict]:
    """Une entrée de recherche par énoncé numéroté de l'assemblage d'une édition."""
    numbering = json.loads((assembly / "numbering.json").read_text())
    labels = numbering.get("entries", {})
    files = {f.get("file"): f for f in numbering.get("files", [])}
    template = numbering.get("lang", {}).get("strings", {}).get("search-alias", "")
    out = []
    bricks = numbering.get("bricks", {})
    supplement = numbering.get("supplement", {}).get("page")
    for label, brick in bricks.items():
        if brick["page"] == supplement:  # un PDF, sans page du site
            continue
        if brick.get("place") == "collection":
            out.append(_collected(label, brick, bricks[brick["of"]], labels[brick["of"]],
                                  numbering["lang"]["strings"], files))
            continue
        entry = labels.get(label)
        if brick.get("kind") not in BOXES or not entry or not entry.get("number"):
            continue
        name, title = entry.get("name", ""), brick.get("title") or ""
        display = f"{name} {entry['number']}".strip()
        page = entry["page"]
        text = _hidden(alias(name, title, template)) + html.escape(title or display, quote=False)
        out.append({
            "objectID": OBJECT_PREFIX + label,
            "href": f"{page}#{label}",
            "title": files.get(entry.get("file"), {}).get("title") or page,
            "section": display + (f" — {title}" if title else ""),
            "text": text,
            "rank": STATEMENT,
        })
    return out + index_entries(numbering, out)


def _collected(label: str, brick: dict, target: dict, entry: dict, strings: dict,
               files: dict) -> dict:
    """L'entrée d'un modèle ou contre-modèle de la collection : sans numéro, il a le nom de son
    rôle et de son énoncé ; son ancre est dans le bloc « Explorer » de celui-ci."""
    drops = brick.get("drops")
    name = (strings["counter-model"].format(hypothesis=target["hypotheses"][drops]) if drops
            else strings["model"])
    title = brick.get("title") or ""
    return {
        "objectID": OBJECT_PREFIX + label,
        "href": f"{brick['page']}#{label}",
        "title": files.get(entry.get("file"), {}).get("title") or brick["page"],
        "section": f"{name} ({entry['name']} {entry['number']})" + (f" — {title}" if title else ""),
        "text": html.escape(title or name, quote=False),
        "rank": STATEMENT,
    }


def index_entries(numbering: dict, statements: list[dict]) -> list[dict]:
    """Une entrée par renvoi de l'index. Une notion définie par un énoncé qui porte déjà son nom
    n'est pas répétée : cet énoncé prend son rang et ses synonymes."""
    named = {s["section"].casefold(): s for s in statements}
    out: list[dict] = []
    seen: dict[tuple, dict] = {}
    for i, mark in enumerate(numbering.get("index", []), 1):
        rank = DEFINITION if mark["definition"] else USAGE
        page = mark["href"].split("#")[0]
        statement = named.get(f"{mark['place']} — {mark['entry']}".casefold())
        same = seen.get((mark["entry"], mark["place"], page))
        if statement or same:
            entry = statement or same
            entry["rank"] = min(entry["rank"], rank)
            entry["text"] = _hidden(", ".join(mark["words"])) + entry["text"]
            continue
        entry = {"objectID": f"{INDEX_PREFIX}{i}", "href": mark["href"], "title": page,
                 "section": f"{mark['entry']} — {mark['place']}",
                 "text": _hidden(", ".join(mark["words"])) + html.escape(mark["entry"], quote=False),
                 "rank": rank}
        seen[mark["entry"], mark["place"], page] = entry
        out.append(entry)
    return out


def supports(numbering: dict) -> dict[str, dict]:
    """Page -> le support (Cours, TD, TP, Examen) et le titre que montrent ses résultats."""
    lang = numbering.get("lang", {})
    names, strings = lang.get("names", {}), lang.get("strings", {})
    out = {}
    for f in numbering.get("files", []):
        kind = f.get("kind")
        if kind == "supplement":
            continue
        order = {"td": 1, "tp": 2, "exam": 3}.get(kind, 0)
        label = names.get(kind, kind.upper()) if order else strings.get("course", "Course")
        # le nom du chapitre (« Chapitre 1 ») est celui de son entrée ; une partie, un TD, un TP aussi
        entry = numbering.get("entries", {}).get(f.get("label"), {})
        kicker = f"{entry.get('name', '')} {entry.get('number', '')}".strip()
        title = " — ".join(x for x in (kicker, f.get("title", "")) if x)
        pages = f.get("programming-pages") or {"": f.get("page")}
        for language, page in pages.items():
            several = f" ({language.capitalize()})" if len(pages) > 1 else ""
            out[page] = {"title": title + several, "support": {"label": label, "order": order}}
    return out


def update(output: Path, assembly: Path) -> int:
    """Remplace les entrées du cours dans output/search.json ; renvoie leur nombre.
    Lève ValueError si l'index existant n'est pas une liste JSON."""
    path = output / "search.json"
    docs = []
    if path.exists():
        try:
            docs = json.loads(path.read_text())
        except json.JSONDecodeError as e:
            raise ValueError(f"{path}: invalid search index ({e})") from e
        if not isinstance(docs, list):
            raise ValueError(f"{path}: invalid search index (not a list)")
    docs = [d for d in docs
            if not str(d.get("objectID", "")).startswith((OBJECT_PREFIX, INDEX_PREFIX))]
    new = entries(assembly)
    docs.extend(new)
    numbering = json.loads((assembly / "numbering.json").read_text())
    pages = supports(numbering)
    languages = " · ".join(a["name"] for a in numbering.get("lang", {}).get("alternates", []))
    for d in docs:
        # en tête de chaque page, les macros puis les liens vers les autres langues : du bruit
        # dans l'extrait du résultat
        text = MACROS.sub("", str(d.get("text", "")))
        d["text"] = text.removeprefix(languages).lstrip("\n") if languages else text
        d.update(pages.get(str(d.get("href", "")).split("#")[0], {}))
    if path.exists() or docs:
        path.write_text(json.dumps(docs, indent=1, ensure_ascii=False) + "\n")
    return len(new)
