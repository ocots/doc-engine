"""The table of contents of the course, on its site: its parts, its chapters and their sections,
with the numbers of the PDF, each one a link.

The menu lists the chapters, and the right of a page its own headers: this page is the one place
that shows the sections of every chapter. The headers ### are folded under their section, without
a number, as on the site. The tutorials and the supplement are not in it: they are documents of
their own."""

from __future__ import annotations

from pathlib import Path

from .resources import markdown_text
from .tree import COURSE, Tree, attr, read_ast, stringify


def _sections(root: Path, f: dict) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """The headers ## of a chapter: (anchor, title, its headers ###, as (anchor, title))."""
    out: list[tuple[str, str, list[tuple[str, str]]]] = []
    for b in read_ast(root / "content" / f["file"]):
        if b["t"] != "Header":
            continue
        level, anchor, title = b["c"][0], attr(b)[0], stringify(b["c"][2])
        if level == 2:
            out.append((anchor, title, []))
        elif level == 3 and out:
            out[-1][2].append((anchor, title))
    return out


def contents_markdown(root: Path, tree: Tree, names: dict, chapters: bool) -> str:
    """The page. `names`: the name of each kind in the language of the work; `chapters`: a file is
    a chapter, not a section of an article."""
    out: list[str] = []
    in_part = False
    for f in tree.files:
        if f["kind"] not in COURSE:
            continue
        number = tree.entries[f["label"]].number
        title = markdown_text(f["title"])
        if f["kind"] == "part":
            in_part = True
            out += [f"## [{names['part']} {number}. {title}]({f['page']}) {{.unnumbered}}", ""]
            continue
        name = f"{names['chapter']} {number}. " if chapters else f"{number}. "
        out += [f"{'###' if in_part else '##'} [{name}{title}]({f['page']}) {{.unnumbered}}", ""]
        sections = _sections(root, f)
        if not sections:
            continue
        # raw lists, tight; the classes of Bootstrap take off the bullets, which would stand next
        # to the triangle of a fold, and align the titles that have none
        out.append('<ul class="ocots-contents list-unstyled">')
        for anchor, text, below in sections:
            link = (f"[{tree.entries[anchor].number} {markdown_text(text)}]"
                    f"({f['page']}#{anchor})")
            if not below:
                out.append(f'<li class="ms-3">{link}</li>')
                continue
            out += [f'<li><details class="ocots-fold"><summary>{link}</summary>',
                    '<ul class="list-unstyled ms-5">']
            out += [f"<li>[{markdown_text(t)}]({f['page']}#{a})</li>" for a, t in below]
            out.append("</ul></details></li>")
        out += ["</ul>", ""]
    return "\n".join(out)
