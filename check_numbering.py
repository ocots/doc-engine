#!/usr/bin/env python3
"""Check that the PDF prints the numbers computed by the assembler.

Usage: tools/check_numbering.py <article.aux> <numbering.json> [<content file>...]

With content files, only the objects of these files are checked: the document is one of
several (the poly, a tutorial); for a tutorial, also the exercises it includes from the
course, numbered 1, 2, ... there; for the slides (their files), the bricks they include, with
the number of the poly.

Every numbered object of numbering.json (parts, sections, statements, remarks,
equations, figures) must appear in the .aux file of the LaTeX run, with the
same number. Exits with status 1 on any difference.
"""

import json
import re
import sys
from pathlib import Path

import console

NEWLABEL = re.compile(r"^\\newlabel\{([^}]+)\}\{\{([^}]*)\}")


def aux_numbers(path: Path) -> dict[str, str]:
    numbers = {}
    for line in path.read_text(errors="replace").splitlines():
        m = NEWLABEL.match(line)
        if m:
            numbers[m.group(1)] = m.group(2)
    return numbers


def latex_label(label: str) -> str:
    """The label of a heading as Pandoc writes it in the LaTeX: é is uxe9 there."""
    return "".join(c if c.isascii() else f"ux{ord(c):x}" for c in label)


def main(argv) -> int:
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    aux = aux_numbers(Path(argv[1]))
    numbering = json.loads(Path(argv[2]).read_text())
    for label in numbering["entries"]:
        if latex_label(label) in aux:
            aux.setdefault(label, aux[latex_label(label)])
    entries = numbering["entries"]
    errors = []
    checked = 0
    for label, e in entries.items():
        if e["kind"] == "prose" or e.get("counter") is None:
            continue
        if len(argv) > 3 and e["file"] not in argv[3:]:
            continue
        checked += 1
        if label not in aux:
            errors.append(f"{label}: not in the PDF")
        elif aux[label] != e["number"]:
            errors.append(f"{label}: PDF {aux[label]}, assembler {e['number']}")
    # a tutorial: the exercises it includes from the course, with their number there
    for f in numbering.get("files", []):
        if len(argv) > 3 and f["file"] in argv[3:]:
            for label, n in f.get("exercises", {}).items():
                checked += 1
                if label not in aux:
                    errors.append(f"{label}: not in the PDF")
                elif aux[label] != str(n):
                    errors.append(f"{label}: PDF {aux[label]}, tutorial {n}")
    # the slides in PDF: the bricks their slides files include, with the number of the poly
    for f in numbering.get("files", []):
        if len(argv) > 3 and f.get("slides") in argv[3:]:
            for label in f.get("slides-bricks", []):
                e = entries[label]
                if e["kind"] == "prose" or e.get("counter") is None:
                    continue
                checked += 1
                if label not in aux:
                    errors.append(f"{label}: not in the PDF")
                elif aux[label] != e["number"]:
                    errors.append(f"{label}: PDF {aux[label]}, assembler {e['number']}")
    for err in errors:
        console.error(f"{err}")
    if errors:
        return 1
    console.ok(f"numbering: the PDF prints the assembler's numbers ({checked} labels)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
