"""The activities of a course and their page, generated from content/activities.toml.

An activity is a page of its own, written by hand: render/activites/<name>.html, with its
thumbnail <name>.svg. The file declares them, and is the single source of the page
"Activities" of the site: a card each, by chapter, in the order of the course.

    [[activity]]
    name = "atelier-epsilon-n"
    about = "def:convergence"     # the statement it is about: it gives the chapter
    type = "explore"              # explore, play or quiz
    minutes = 5
    title.fr = "Atelier ε–N"      # a language without a title does not show the activity
    summary.fr = "Resserrer la bande autour de la limite."
"""

from __future__ import annotations

import tomllib
from pathlib import Path

TYPES = ("explore", "play", "quiz")
FOLDER = "activites"


class ActivityError(ValueError):
    """An invalid content/activities.toml."""


def load(root: Path, language: str) -> list[dict]:
    """The activities that have a title in `language`; every invalid entry is refused, in
    any language."""
    path = root / "content/activities.toml"
    if not path.exists():
        return []
    try:
        rows = tomllib.loads(path.read_text()).get("activity", [])
    except tomllib.TOMLDecodeError as e:
        raise ActivityError(f"content/activities.toml: invalid TOML: {e}") from e
    out, names = [], set()
    for i, row in enumerate(rows, 1):
        name = row.get("name")
        where = f"content/activities.toml: activity {name or i}"
        for key in ("name", "about"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ActivityError(f"{where}: {key} must be a non-empty string")
        if name in names:
            raise ActivityError(f"{where}: declared twice")
        names.add(name)
        if row.get("type") not in TYPES:
            raise ActivityError(f"{where}: type must be one of {', '.join(TYPES)}")
        if not isinstance(row.get("minutes"), int) or row["minutes"] < 1:
            raise ActivityError(f"{where}: minutes must be a positive integer")
        titles, summaries = row.get("title"), row.get("summary")
        if not isinstance(titles, dict) or not isinstance(summaries, dict) \
                or not titles or titles.keys() != summaries.keys():
            raise ActivityError(f"{where}: title and summary must be given in the same languages")
        for suffix in ("html", "svg"):
            if not (root / "render" / FOLDER / f"{name}.{suffix}").is_file():
                raise ActivityError(f"{where}: no file render/{FOLDER}/{name}.{suffix}")
        if language in titles:
            out.append({"name": name, "about": row["about"], "type": row["type"],
                        "minutes": row["minutes"], "title": titles[language].strip(),
                        "summary": summaries[language].strip()})
    return out


def unknown(activities: list[dict], tree) -> list[str]:
    """The activities about a statement that the course does not have."""
    return [f"content/activities.toml: activity {a['name']}: unknown label {a['about']}"
            for a in activities if a["about"] not in tree.entries]


def markdown(activities: list[dict], tree, names: dict, strings: dict,
             division: str = "section") -> str:
    """The body of the page: a section per chapter, a card per activity. The title of a card
    is a heading, so that the table of contents of the page lists the activities."""
    out = []
    for f in tree.files:
        here = [a for a in activities
                if a["about"] in tree.entries and tree.entries[a["about"]].page == f["page"]]
        if not here:
            continue
        # in the order of the statements of the chapter, then of the file
        order = {label: i for i, label in enumerate(tree.entries)}
        here.sort(key=lambda a: order[a["about"]])
        number = f"{names[division]} {f['number']}. " if f.get("number") else ""
        out += [f"## {number}{f.get('title', '')} {{.unnumbered}}", "", ":::: {.activites-grille}"]
        for a in here:
            href = f"{FOLDER}/{a['name']}"
            out += ["", "::: {.activite-carte}",
                    f"### [{a['title']}]({href}.html){{.activite-lien}} "
                    f"{{#activite-{a['name']} .unnumbered}}", "",
                    f"![]({href}.svg){{.activite-vignette .nolightbox}}", "",
                    f"[**{strings['activity-' + a['type']]}** · {a['minutes']} min · "
                    f"@{a['about']}]{{.activite-type}}", "",
                    f"[{a['summary']}]{{.activite-resume}}", ":::"]
        out += ["", "::::", ""]
    return "\n".join([strings["activities-intro"], "", *out]) if out else ""
