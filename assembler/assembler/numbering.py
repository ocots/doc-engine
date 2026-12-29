"""The numbers of the headers, the bricks and the equations, as LaTeX counts them.

The assembler gives every object its number before any rendering, so that the site, the PDFs
and the slides show the same one; the PDF build checks that LaTeX agrees. The rules of the
counters (what a new chapter or section starts again) are here, and only here.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from .tree import DOCUMENTS, PREFIXES, AssemblyError, Entry, equation_labels

COUNTERS = ("part", "section", "subsection", "subsubsection", "theorem", "assumption", "remark", "example",
            "equation", "figure", "exercise", *DOCUMENTS)


def roman(n: int) -> str:
    out = ""
    for v, s in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            out, n = out + s, n - v
    return out


class Numbering:
    """The counters, and the entry of each numbered object. `names`: the name of each kind in the
    language of the work; `division`: what a file is, a "section" or a "chapter"."""

    def __init__(self, names: dict, division: str):
        self.names = names
        self.division = division
        # the LaTeX counters of the three levels of headers of a file
        self.top, self.sub, self.subsub = (
            ("chapter", "section", "subsection") if division == "chapter"
            else ("section", "subsection", "subsubsection"))
        self.c = dict.fromkeys(COUNTERS, 0)
        self.others = dict.fromkeys(COUNTERS, 0)  # those of the supplement (supplement())
        self.letters = False  # in the supplement: its chapters are A, B, C
        self.entries: dict[str, Entry] = {}

    def add(self, f: dict, label: str, kind: str, name: str = "", number: str = "",
            counter: str | None = None, value: int | None = None,
            title: str | None = None) -> None:
        if label in self.entries:
            raise AssemblyError(f"{f['file']}: label defined twice: {label} (first in "
                                f"{self.entries[label].file})")
        self.entries[label] = Entry(label, kind, name, number, counter, value,
                                    f["page"], f["file"], title)

    def reset(self, *counters: str) -> None:
        self.c.update(dict.fromkeys(counters, 0))

    @contextmanager
    def apart(self) -> Iterator[None]:
        """A document of its own is numbered apart: the counters of the course come back after
        it, except those that count the documents."""
        saved = dict(self.c)
        self.reset("section", "subsection", "subsubsection", "theorem", "assumption", "remark", "example",
                   "equation", "exercise")
        yield
        self.c = saved | {k: self.c[k] for k in DOCUMENTS}

    @contextmanager
    def supplement(self) -> Iterator[None]:
        """A chapter of the supplement: that document counts on its own, in letters."""
        self.c, self.others, self.letters = self.others, self.c, True
        yield
        self.c, self.others, self.letters = self.others, self.c, False

    # ------------------------------------------------------------ headers

    def document(self, f: dict, label: str) -> None:
        """The title of a tutorial, a practical work or an exam."""
        kind = f["kind"]
        self.c[kind] += 1
        f.setdefault("number", str(self.c[kind]))  # an exam: its year and its session
        self.add(f, label, kind, self.names[kind], f["number"])

    def document_section(self, f: dict, label: str) -> None:
        """A section of such a document: \\section of the class ocots-td; an exam: its parts."""
        self.c["section"] += 1
        name = self.names["part" if f["kind"] == "exam" else "section"]
        self.add(f, label, "section", name, str(self.c["section"]), "section",
                 self.c["section"])

    def part(self, f: dict, label: str) -> None:
        self.c["part"] += 1
        self.add(f, label, "part", self.names["part"], roman(self.c["part"]), "part",
                 self.c["part"])

    def chapter(self, f: dict, label: str) -> None:
        """The title of a file of the course: a chapter, or a section of an article."""
        self.c["section"] += 1
        self.reset("subsection", "subsubsection", "theorem", "remark", "example", "equation",
                   "exercise")
        if self.division == "chapter":  # the figures of a book: per chapter
            self.reset("figure")
        f["number"] = self._file()
        self.add(f, label, "section", self.names[self.division], f["number"], self.top,
                 self.c["section"])

    def section(self, f: dict, label: str) -> None:
        """A header ## of a file of the course."""
        self.c["subsection"] += 1
        self.reset("subsubsection")
        if self.division == "chapter":  # as the template: Théorème 1.2.3 in a book
            self.reset("theorem", "remark", "example", "exercise")
        self.add(f, label, "section", self.names["section"], self._section(), self.sub,
                 self.c["subsection"])

    def subsection(self, f: dict, label: str, title: str) -> None:
        """A header ### of a file of the course: counted, and known by its label when it has one.
        The PDF prints its number; the site does not, so a reference there says its title."""
        self.c["subsubsection"] += 1
        if ":" in label:  # not the identifier that pandoc makes from the title
            self.add(f, label, "subsection", self.names["section"],
                     f"{self._section()}.{self.c['subsubsection']}", self.subsub,
                     self.c["subsubsection"], title)

    def _file(self) -> str:
        """The number of the file: 2, or B in the supplement."""
        n = self.c["section"]
        return chr(ord("A") + n - 1) if self.letters and n else str(n)

    def _section(self) -> str:
        return f"{self._file()}.{self.c['subsection']}"

    # ------------------------------------------------------------ bricks and equations

    def brick(self, f: dict, label: str, kind: str) -> None:
        prefix_kind, _, counter = PREFIXES[label.split(":", 1)[0]]
        self.c[counter] += 1
        value = self.c[counter]
        book = self.division == "chapter"
        if counter == "assumption":  # H1, H2, … through the whole document, as the template
            number = f"H{value}"
        elif counter == "figure":  # a book: 1.2
            number = f"{self._file()}.{value}" if book else str(value)
        elif f["kind"] in DOCUMENTS:  # Exercice 3 of a tutorial
            number = str(value)
        else:
            number = f"{self._section() if book else self._file()}.{value}"
        self.add(f, label, kind, self.names[prefix_kind], number, counter, value)

    def equations(self, f: dict, fragment) -> None:
        for label in equation_labels(fragment):
            self.c["equation"] += 1
            self.add(f, label, "equation", "", f"{self._file()}.{self.c['equation']}",
                     "equation", self.c["equation"])
