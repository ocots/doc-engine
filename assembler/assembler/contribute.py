"""The message to the readers: check, reproduce, contribute (agent-rules, open-documents.md, CTB1).

It is written once, here, and generated from the public repository (content/metadata.toml:
`repository`): on the home page of the site, the pages "Formalisation" and "How this course is
made", the title page of the PDF, and, by the publication, in README.md and REPRODUCE.md. A
document without a public repository has none of it.

`discuss` gives what the button "Suggest or report" of every page needs: the filter writes it in
the page with the statements of that page (render/filters/ocots/titles.lua), and the script of
ocots-style (assets/explorer.html) makes the button, the window and the address of the issue.
"""

from __future__ import annotations

from dataclasses import dataclass

WORDS = {
    "en": {
        "message": "This work is open and evolves. You can read it, redo its proofs and run its "
                   "computations again. **Found an error, a gap, a result you cannot reproduce? "
                   "[Open an issue]({issues})**: even a doubt or a question helps.",
        "notice": "An error, a doubt? <{issues}>",
        "development": "development",
        "after": "development, after {after}",
        "title": "Check and contribute",
        "means": "Several means add confidence in what this work claims, and none is enough alone:",
        "proofs": "the written proofs, which you can read and redo",
        "lean": "for some of the statements, a proof in Lean, checked by a computer (page "
                "[{page}](formalisation.html))",
        "models": "**models**, which satisfy the hypotheses of a statement, and "
                  "**counter-models**, which show that one of them cannot be removed",
        "code": "computations that you can run again, in the practicals",
        "caveat": "Lean checks the proofs, not that the formal statement says the same as the "
                  "text. The author does not systematically review this correspondence: "
                  "comparing the two is a good way to contribute.",
        "reproduce": "The page [{file}]({url}) of the public repository says how to redo "
                     "everything on your machine.",
        "pull-requests": "This repository is written by a publication tool: nothing is changed in "
                         "it by hand, and a pull request cannot be merged here as it is. The author "
                         "carries the change over to the source and credits its author.",
    },
    "fr": {
        "message": "Ce travail est ouvert et il évolue. Vous pouvez le relire, refaire ses preuves "
                   "et relancer ses calculs. **Une erreur, un oubli, un résultat que vous n'arrivez "
                   "pas à reproduire ? [Ouvrez une issue]({issues})** : même un doute ou une "
                   "question est utile.",
        "notice": "Une erreur, un doute ? <{issues}>",
        "development": "développement",
        "after": "développement, après {after}",
        "title": "Vérifier et contribuer",
        "means": "Plusieurs moyens augmentent la confiance dans ce que ce travail affirme, et aucun "
                 "ne suffit seul :",
        "proofs": "les démonstrations rédigées, que l'on peut relire et refaire",
        "lean": "pour une partie des énoncés, une preuve en Lean, vérifiée par ordinateur (page "
                "[{page}](formalisation.html))",
        "models": "des **modèles**, qui vérifient les hypothèses d'un énoncé, et des "
                  "**contre-modèles**, qui montrent qu'on ne peut pas retirer l'une d'elles",
        "code": "des calculs que l'on peut relancer, dans les travaux pratiques",
        "caveat": "Lean vérifie les preuves, pas que l'énoncé formel dit la même chose que le texte. "
                  "L'auteur ne relit pas systématiquement cette correspondance : comparer les deux "
                  "est une bonne façon de contribuer.",
        "reproduce": "La page [{file}]({url}) du dépôt public dit comment tout refaire sur sa "
                     "machine.",
        "pull-requests": "Ce dépôt est écrit par un outil de publication : il ne se modifie pas à la "
                         "main, et une pull request ne peut pas y être fusionnée telle quelle. "
                         "L'auteur reporte la modification dans la source et en crédite l'auteur.",
    },
}


# the forms that the button opens (publication/issues/): an error; a question, an idea. They are in
# the language of the work, for every language of the site (reproduce.write_forms)
FORMS = {"en": {"error": "1-error.yml", "question": "4-suggestion.yml"},
         "fr": {"error": "1-erreur.yml", "question": "4-suggestion.yml"}}


@dataclass(frozen=True)
class Means:
    """What a reader can check, besides the written proofs."""
    lean: bool = False      # statements linked to Lean
    models: bool = False    # models or counter-models
    code: bool = False      # practical works

    @property
    def reproducible(self) -> bool:
        return self.lean or self.code


def words(language: str) -> dict:
    return WORDS.get(language, WORDS["en"])


def issues_url(repository: str) -> str:
    """Where a reader opens an issue: the choice of a form (CTB2)."""
    return f"https://github.com/{repository}/issues/new/choose"


def version_text(status, language: str) -> str:
    """The version, as the reader would write it in the field "Version" of a form."""
    w = words(language)
    if status and status.version:
        return status.version
    after = (status.after or "").lstrip("v") if status else ""
    return w["after"].format(after=after) if after else w["development"]


def site_address(meta: dict) -> str:
    """The address of the site in the language of `meta`, "" without a published site."""
    site = meta.get("site", "").rstrip("/")
    return f"{site}/{meta['language']}" if site and meta["language"] != meta.get(
        "original-language", meta["language"]) else site


def discuss(meta: dict, status) -> dict | None:
    """What the button "Suggest or report" needs, None without a public repository.

    `source` starts the address of a file of the repository. It names no version: the publication
    does not tag the public repository, which holds one version, the one online. The issue gives
    the version in words.
    """
    repository = meta.get("repository", "")
    if not repository:
        return None
    language, original = meta["language"], meta["original-language"]
    github = f"https://github.com/{repository}"
    out = {"version": version_text(status, original), "source": f"{github}/blob/HEAD/",
           "search": f"{github}/issues?q=",
           "forms": {k: f"{github}/issues/new?template={file}"
                     for k, file in FORMS.get(original, FORMS["en"]).items()}}
    if meta.get("site"):
        out["address"] = f"{site_address(meta)}/"
    return out


def message(repository: str, language: str) -> str:
    """The invitation to the readers (Markdown), "" without a public repository."""
    return words(language)["message"].format(issues=issues_url(repository)) if repository else ""


def notice(repository: str, language: str) -> str:
    """The same in one line, for the title page of the PDF."""
    return words(language)["notice"].format(issues=issues_url(repository)) if repository else ""


def reproduce_file(language: str, original: str) -> str:
    """The page "Reproduce" in a language: REPRODUCE.md in that of the document."""
    return "REPRODUCE.md" if language == original else f"REPRODUCE.{language}.md"


def reproduce_link(repository: str, language: str, original: str) -> str:
    file = reproduce_file(language, original)
    return words(language)["reproduce"].format(
        file=file, url=f"https://github.com/{repository}/blob/HEAD/{file}")


def section(repository: str, language: str, original: str, means: Means, lean_page: str) -> str:
    """The section "Check and contribute" of the page "How this course is made"."""
    if not repository:
        return ""
    w = words(language)
    items = [w["proofs"]]
    items += [w["lean"].format(page=lean_page)] if means.lean else []
    items += [w["models"]] if means.models else []
    items += [w["code"]] if means.code else []
    end = " ;" if language == "fr" else ";"
    out = [f"## {w['title']}", "", w["means"], "",
           *(f"- {item}{'.' if item is items[-1] else end}" for item in items), ""]
    out += [w["caveat"], ""] if means.lean else []
    out += [reproduce_link(repository, language, original), ""] if means.reproducible else []
    return "\n".join([*out, message(repository, language), ""])
