"""La version d'un cours et son année, affichées une fois (pilote ocourses/.github#2, § 4).

Un cours n'a pas les étapes d'un travail de recherche (conventions d'oresearchlab) : il a
des versions 0.x jusqu'à 1.0, puis une version à chaque rentrée. La version d'un build est
calculée depuis git, comme pour un article :

- un build fait depuis un tag vX.Y.Z est cette version ;
- tout autre build est une version de développement, après le dernier tag s'il y en a un.

L'année universitaire est celle de content/metadata.toml (`year`). Le journal des versions,
pour les étudiants, est content/journal.md : un build de version exige l'entrée de sa
version (« ## X.Y.Z ») ; un build de développement sans entrée « ## À venir » (en anglais :
« ## Unreleased ») est averti. Un document qui n'est pas un cours (`kind = "document"`) n'a pas d'année universitaire :
son absence n'est pas signalée.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .status import last_tag, tag_of

JOURNAL = "journal.md"
ENTRY = re.compile(r"^##\s+(\d+\.\d+\.\d+)\b", re.MULTILINE)
UPCOMING = re.compile(r"^##\s+(À venir|Unreleased)\b", re.MULTILINE | re.IGNORECASE)

WORDS = {
    "fr": {"version": "Version", "development": "Version de développement",
           "after": "après", "none": "aucune version publiée", "year": "année",
           "journal": "journal des versions"},
    "en": {"version": "Version", "development": "Development version",
           "after": "after", "none": "no version released yet", "year": "year",
           "journal": "changelog"},
}


@dataclass
class CourseStatus:
    version: str | None   # the version of this build, None for a development build
    after: str | None     # for a development build: the last version tag before it
    year: str
    language: str

    @property
    def label(self) -> str:
        w = WORDS[self.language]
        return w["version"] if self.version else w["development"]

    def asdict(self) -> dict:
        return asdict(self)

    def markdown(self, journal_link: str = "journal.html", badge: bool = False,
                 year: bool = True) -> str:
        """The status line, for the site and the PDF. With `badge` (the home page of the
        site), the version is a pill, .ocots-version (ocots-style), and what follows a
        development version comes after it. Without `year`, the year is left out: the
        title page of the poly already prints it, as its date."""
        w = WORDS[self.language]
        if badge:
            parts = [f"[{w['version']} {self.version}]{{.ocots-version}}" if self.version
                     else f"[{w['development']}]{{.ocots-version}}"]
            if not self.version:
                parts.append(f"{w['after']} {self.after}" if self.after else w["none"])
        elif self.version:
            parts = [f"**{w['version']} {self.version}**"]
        elif self.after:
            parts = [f"**{w['development']}** ({w['after']} {self.after})"]
        else:
            parts = [f"**{w['development']}** ({w['none']})"]
        if self.year and year:
            parts.append(f"{w['year']} {self.year}")
        if journal_link:
            parts.append(self.journal(journal_link))
        return " · ".join(parts)

    def journal(self, link: str) -> str:
        """The link to the changelog, on its own: the foot of the first page of a tutorial."""
        return f"[{WORDS[self.language]['journal']}]({link})"


def compute(meta: dict, version: str | None, after: str | None,
            journal: str | None) -> tuple[CourseStatus, list[str], list[str]]:
    """The status, and the errors and warnings, from values already read (testable)."""
    errors: list[str] = []
    warnings: list[str] = []
    language = meta.get("language", "en")
    status = CourseStatus(version, None if version else (after or "").lstrip("v") or None,
                          meta.get("year", ""), language if language in WORDS else "en")
    if not status.year and meta.get("kind", "course") == "course":
        warnings.append('content/metadata.toml: no year (year = "2026-2027"), shown with the version')
    if journal is None:
        (errors if version else warnings).append(f"content/{JOURNAL} is missing: the changelog "
                                                 "for the students")
    elif version and version not in ENTRY.findall(journal):
        errors.append(f"content/{JOURNAL}: no entry '## {version}' for this version")
    elif not version and not UPCOMING.search(journal):
        upcoming = "À venir" if language == "fr" else "Unreleased"
        warnings.append(f"content/{JOURNAL}: no entry '## {upcoming}' for what changed "
                        "since the last version")
    return status, errors, warnings


def load(root: Path, meta: dict) -> tuple[CourseStatus, list[str], list[str]]:
    path = root / "content" / JOURNAL
    return compute(meta, tag_of(root), last_tag(root),
                   path.read_text() if path.exists() else None)
