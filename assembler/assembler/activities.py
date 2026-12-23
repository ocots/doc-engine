"""The activities of a course: their page, their cards and their notes, from content/activities.toml.

An activity is a page of its own, written by hand: render/activites/<name>.html, with its
thumbnail <name>.svg. The file declares them, and is the single source of the page
"Activities" of the site: a card each, by chapter, in the order of the course.

A chapter places an activity where it is useful, with the sentence that brings it:

    ::: {activity="atelier-epsilon-n"}
    The workshop lets you try other sequences.
    :::

The site shows the sentence and the card. A PDF has neither: it has a footnote, with the
address of the activity, at the end of the paragraph before. The slides have this note on the
first slide that shows the statement the activity is about (render/filters/ocots.lua).

    [[activity]]
    name = "atelier-epsilon-n"
    about = "def:convergence"     # the statement it is about: it gives the chapter
    type = "manipulate"           # manipulate, play or quiz
    minutes = 5
    title.fr = "Atelier ε–N"      # a language without a title does not show the activity
    summary.fr = "Resserrer la bande autour de la limite."
"""

from __future__ import annotations

import tomllib
from pathlib import Path

TYPES = ("manipulate", "play", "quiz")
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


def placed(root: Path, tree) -> list[str]:
    """The activities that a chapter places and that content/activities.toml does not declare."""
    path = root / "content/activities.toml"
    rows = tomllib.loads(path.read_text()).get("activity", []) if path.exists() else []
    names = {row["name"] for row in rows}
    return [f"{file}: activity {name}: not in content/activities.toml"
            for name, file in tree.activities.items() if name not in names]


def numbering(activities: list[dict], tree, meta: dict) -> list[dict]:
    """What the filter reads (docs/numbering.md). The address is for the PDF: only a course
    with a published site has one."""
    site = meta.get("site", "").rstrip("/")
    if site and meta["language"] != meta.get("original-language", meta["language"]):
        site += "/" + meta["language"]
    out = []
    for a in activities:
        if a["about"] in tree.entries:
            page = f"{FOLDER}/{a['name']}.html"
            out.append({**a, "page": page, "image": f"{FOLDER}/{a['name']}.svg",
                        **({"url": f"{site}/{page}"} if site else {})})
    return out


def unknown(activities: list[dict], tree) -> list[str]:
    """The activities about a statement that the course does not have."""
    return [f"content/activities.toml: activity {a['name']}: unknown label {a['about']}"
            for a in activities if a["about"] not in tree.entries]


def markdown(activities: list[dict], tree, names: dict, strings: dict,
             division: str = "section") -> str:
    """The body of the page: a section per chapter, a card per activity. A card is a
    section, not a div: Pandoc leaves the headings of a div out of the table of contents."""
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
        out += [f"## {number}{f.get('title', '')} {{.unnumbered .activites-grille}}", ""]
        for a in here:
            href = f"{FOLDER}/{a['name']}"
            out += [f"### [{a['title']}]({href}.html){{.activite-lien}} "
                    f"{{#activite-{a['name']} .unnumbered .activite-carte}}", "",
                    f'![]({href}.svg){{.activite-vignette .nolightbox alt=""}}', "",
                    f"[**{strings['activity-' + a['type']]}** · {a['minutes']} min · "
                    f"@{a['about']}]{{.activite-type}}", "",
                    f"[{a['summary']}]{{.activite-resume}}", ""]
    return "\n".join([strings["activities-intro"], "", *out]) if out else ""
