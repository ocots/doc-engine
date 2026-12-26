"""La page « Comment ce cours est fait » du site, et la notice du poly (issue #68).

Le texte canonique — ce que les conventions garantissent, la méthode de relecture, la
place de l'agent — est écrit une seule fois, dans ocourses/conventions
(comment-cest-fait.md) : la page du site n'y renvoie, au tag épinglé par le cours, et ne
porte que ce qui est propre au cours, calculé depuis les sources et non recopié :

- les versions épinglées, lues dans les pointeurs des sous-modules conventions/ et
  template/ (un tag vX.Y.Z quand le pointeur est dessus, le commit sinon) ;
- le dépôt public, déjà déclaré dans content/metadata.toml (repository) ;
- ce qu'un lecteur peut vérifier et comment contribuer (contribute.py) ;
- un court texte libre, facultatif (metadata.toml : about, traduisible comme le titre).

Le poly n'a pas d'avant-propos : une ligne de notice au bas de sa page de titre
(\notice de latex-template) renvoie à la page du site. Elle n'est écrite que si le
template épinglé connaît \notice (grep de son carrier book) ; pareil pour le lien vers
la page commune, qui n'existe que depuis la version des conventions qui l'ajoute (dans la
langue du site si cette version a sa traduction, en français sinon, et la page le dit) : dans
les deux cas, un sous-module présent mais trop ancien donne un avertissement, un
sous-module absent (un cours d'essai) rien du tout.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import contribute
from .contribute import Means

TAG = re.compile(r"^v\d+\.\d+\.\d+$")
COMMON_PAGE = "comment-cest-fait.md"  # in French; its translations are <stem>.<language>.md
COMMON_LANGUAGE = "fr"
CONVENTIONS_REPO = "https://github.com/ocourses/conventions"
TEMPLATE_REPO = "https://github.com/ocots/latex-template"
CARRIER = "tex/carrier/ocots-carrier-book.sty"
TD_CARRIER = "tex/carrier/ocots-carrier-article.sty"  # the tutorials and the exams

WORDS = {
    "fr": {
        "colon": " : ",
        "rules": "Les règles suivies",
        "rules-text": "Ce cours est écrit selon des conventions de rédaction ouvertes et "
                      "composé avec un template ouvert, tous deux épinglés en version :",
        "conventions": "conventions de rédaction",
        "template": "template de composition",
        "how": "Comment il est écrit",
        "common-title": "« Comment ce cours est fait »",
        "how-text": "La rédaction et les relectures sont menées avec l'assistance d'un agent "
                    "conversationnel. L'auteur décide de ce qui est intégré, mais il ne relit "
                    "pas chaque modification dans le détail. La page {page} des "
                    "conventions dit quelles règles sont suivies, comment se font les "
                    "relectures et quelle est la place de l'agent.",
        "repo": "Le dépôt",
        "repo-text": "Le dépôt public [{repo}]({url}) contient de quoi lire, vérifier et "
                     "refaire ce travail. Les sources du texte n'y sont pas : le texte est en "
                     "entier dans le PDF et sur le site.",
        "notice": "Comment ce cours est fait : rédaction assistée d'un agent, selon "
                  "des conventions ouvertes — <{url}>",
    },
    "en": {
        "colon": ": ",
        "rules": "The rules it follows",
        "rules-text": "This course is written along open writing conventions and typeset "
                      "with an open template, both pinned to a version:",
        "conventions": "writing conventions",
        "template": "typesetting template",
        "how": "How it is written",
        "common-title": "\"How this course is made\"",
        "in-french": "in French",
        "how-text": "The writing and the proofreading are done with the assistance of a "
                    "conversational agent. The author decides what goes in, but does not read "
                    "every change in detail. The page {page} of the conventions says "
                    "which rules are followed, how the proofreading is done, and what "
                    "role the agent plays.",
        "repo": "The repository",
        "repo-text": "The public repository [{repo}]({url}) holds what you need to read, "
                     "check and redo this work. The sources of the text are not there: the "
                     "full text is in the PDF and on the site.",
        "notice": "How this course is made: written with the assistance of an agent, "
                  "along open conventions — <{url}>",
    },
}


# The words of a document that is not a course (metadata.toml: kind = "document").
DOCUMENT = {
    "fr": {
        "rules-text": WORDS["fr"]["rules-text"].replace("Ce cours", "Ce document", 1),
        "notice": WORDS["fr"]["notice"].replace("ce cours", "ce document", 1),
    },
    "en": {
        "rules-text": WORDS["en"]["rules-text"].replace("This course", "This document", 1),
        "notice": WORDS["en"]["notice"].replace("this course", "this document", 1),
    },
}


@dataclass
class Pin:
    """A pinned shared piece: the displayed version (git describe) and the ref links
    point to (the tag when the pin is exactly on one, the commit otherwise)."""
    display: str
    ref: str


@dataclass
class About:
    """What the page and the notice are computed from (the IO is in `load`)."""
    conventions: Pin | None
    template: Pin | None
    common_page: bool        # the pinned conventions carry comment-cest-fait.md
    notice_command: bool     # the pinned template knows \notice
    repository: str          # "org/repo" from metadata.toml, "" when undeclared
    site: str                # the published site, "" when undeclared
    free: str                # the free text of the course (metadata.toml: about), if any
    td_notice: bool = False  # the pinned template knows \notice in a tutorial (#127)
    means: Means = Means()   # what a reader can check (set once the tree is read)
    # the languages in which the pinned conventions translate the common page
    common_translations: frozenset[str] = frozenset()
    kind: str = "course"     # or "document" (metadata.toml: kind)


def _git(cwd: Path, *args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                       check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def pin(root: Path, name: str) -> Pin | None:
    """The pin of the submodule `name` of the course, None when it is not checked out."""
    sub = root / name
    if not sub.is_dir() or not any(sub.iterdir()):
        return None
    describe = _git(sub, "describe", "--tags", "--always")
    commit = _git(sub, "rev-parse", "HEAD")
    if not describe or not commit:
        return None
    return Pin(display=describe, ref=describe if TAG.match(describe) else commit)


def _words(language: str, kind: str = "course") -> dict:
    code = language if language in WORDS else "en"
    return WORDS[code] | (DOCUMENT[code] if kind == "document" else {})


def common_language(about: About, language: str) -> str:
    """The language of the common page a site in `language` links to: its own, else the one of
    the words around the link, else French, the language it is written in."""
    for x in (language, language if language in WORDS else "en"):
        if x == COMMON_LANGUAGE or x in about.common_translations:
            return x
    return COMMON_LANGUAGE


def common_link(about: About, language: str) -> str:
    """The link to the common page: at the pinned ref when the pin carries it, the
    repository otherwise (a pin older than the page cannot link it)."""
    if about.common_page and about.conventions:
        found = common_language(about, language)
        name = COMMON_PAGE if found == COMMON_LANGUAGE else f"{Path(COMMON_PAGE).stem}.{found}.md"
        return f"{CONVENTIONS_REPO}/blob/{about.conventions.ref}/{name}"
    return CONVENTIONS_REPO


def common_citation(about: About, language: str) -> str:
    """The common page as the text cites it: its own title, and its language when the reader
    would not expect it."""
    w = _words(language)
    link = common_link(about, language)
    if common_language(about, language) == COMMON_LANGUAGE and "in-french" in w:
        return f"[{WORDS[COMMON_LANGUAGE]['common-title']}]({link}) ({w['in-french']})"
    return f"[{w['common-title']}]({link})"


def page_markdown(about: About, language: str, original: str | None = None,
                  lean_page: str = "Formalisation") -> str:
    """The body of the page (its title is in the front matter), in one language. `original` is
    the language of the course (by default, this one)."""
    w = _words(language, about.kind)
    out = []
    if about.conventions or about.template:
        items = []
        if about.conventions:
            items.append(f"{w['conventions']}{w['colon']}[{about.conventions.display}]"
                         f"({CONVENTIONS_REPO}/tree/{about.conventions.ref})")
        if about.template:
            items.append(f"{w['template']}{w['colon']}[{about.template.display}]"
                         f"({TEMPLATE_REPO}/tree/{about.template.ref})")
        out += [f"## {w['rules']}", "", w["rules-text"], ""]
        out += [f"- {item}" for item in items] + [""]
    out += [f"## {w['how']}", "", w["how-text"].format(page=common_citation(about, language)), ""]
    if about.repository:
        out += [f"## {w['repo']}", "",
                w["repo-text"].format(repo=about.repository,
                                      url=f"https://github.com/{about.repository}"), "",
                contribute.section(about.repository, language, original or language, about.means,
                                   lean_page)]
    if about.free.strip():
        out += [about.free.strip(), ""]
    return "\n".join(out).rstrip() + "\n"


def notice(about: About, language: str, original: str) -> str:
    """The one-line notice of the title page of the poly, "" when there is nowhere to
    point to. A translation of the site has its pages in <code>/."""
    w = _words(language, about.kind)
    base = about.site.rstrip("/") or (
        f"https://github.com/{about.repository}" if about.repository else "")
    if not base:
        return ""
    if about.site and language != original:
        base = f"{base}/{language}"
    line = w["notice"].format(url=f"{base}/apropos.html" if about.site else base)
    invitation = contribute.notice(about.repository, language)
    return f"{line}. {invitation}" if invitation else line


def knows_notice(root: Path, carrier: str) -> bool:
    """Whether the pinned template defines \\notice in this carrier."""
    file = root / "template" / carrier
    return file.is_file() and "\\newcommand{\\notice}" in file.read_text()


def load(root: Path, meta: dict) -> tuple[About, list[str]]:
    """The pins read in the submodules and the metadata, and the warnings. A submodule
    present but too old for the page or the notice is a warning ; absent, nothing (the
    small courses of the tests have none)."""
    warnings: list[str] = []
    conv, tmpl = pin(root, "conventions"), pin(root, "template")
    common = (root / "conventions" / COMMON_PAGE).is_file()
    stem = Path(COMMON_PAGE).stem
    translations = frozenset(p.name.split(".")[1]
                             for p in (root / "conventions").glob(f"{stem}.??.md"))
    has_notice, td_notice = knows_notice(root, CARRIER), knows_notice(root, TD_CARRIER)
    if conv and not common:
        warnings.append(f"conventions {conv.display}: pinned before {COMMON_PAGE}: the "
                        "about page links the repository, not the page — update the pin")
    if tmpl and not has_notice:
        warnings.append(f"template {tmpl.display}: pinned before \\notice: the poly has no "
                        "notice on its title page — update the pin")
    if tmpl and not td_notice:
        warnings.append(f"template {tmpl.display}: pinned before \\notice in the tutorials: "
                        "their link to the changelog stays under the title — update the pin")
    free = meta.get("about", "")
    return About(conv, tmpl, common, has_notice,
                 meta.get("repository", ""), meta.get("site", ""), free, td_notice,
                 common_translations=translations, kind=meta.get("kind", "course")), warnings
