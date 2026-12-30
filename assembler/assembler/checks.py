"""What the checks of ./build test found, for a program to read (docs/checks.md).

CHECKS is the only list of them: a result is given under one of its names, or refused. The
assembler records the checks of the text and passes them to ./build (--messages); ./build adds
its own and writes out/internal/checks.json.
"""

from __future__ import annotations

from collections.abc import Iterable

FORMAT = 1

# name -> the rule of ocourses/conventions that the check is about, None when there is none. A
# rule is named only when the conventions say that the engine checks it, in whole or in part: an
# audit does not look again at what a rule named here covers.
BUILD = {                       # run by ./build itself
    "lean-library": None,       # the library compiles
    "quarto-files": None,       # the Quarto files load what they must
    "personal-data": None,
    "julia-tests": None,        # the tests of code/
    "style": None,              # the tokens and the linter of the style
}
TEXT = {                        # run by the assembler, in every language
    "sources": None,            # the settings and the text can be read
    "references": "C5",         # a reference leads to a label that exists
    "activities": None,         # declared, and placed in the text
    "version": None,            # the version, the year, the changelog
    "pins": None,               # the shared pieces are recent enough
    "lean-links": None,         # the statements and the library go together
    "boxes-in-a-row": "P2",
    "remarks-in-a-row": "P5",
    "index": None,
    "home-cards": None,         # the first sentence of a chapter fits on its card
    "translations": None,
    "unused-files": "ILL4",     # a figure, data or a script that nothing uses
    "views": None,              # what each view shows
    "slides": None,             # the slides of the chapters
    "bibliography": None,
    "pages": None,              # what the generated pages need
}
CHECKS = BUILD | TEXT

RAN, FAILED, SKIPPED = "ran", "failed", "skipped"
STOPPED = "an earlier check stopped the build"
PLACE = ("label", "file")


class Results:
    """The checks that ran, were skipped or failed. One that nobody recorded did not run."""

    def __init__(self) -> None:
        self.checks: dict[str, dict] = {}
        self.last: dict[str, dict] = {}  # those of the last language added

    def _entry(self, name: str) -> dict:
        if name not in CHECKS:
            raise KeyError(f"{name}: not a check of assembler/checks.py")
        return self.checks.setdefault(name, {"status": RAN, "findings": [], "ignored": []})

    def ran(self, name: str, warnings: Iterable[str] = (), errors: Iterable[str] = ()) -> None:
        """The check NAME ran and gave these messages (tree.Warning_ when their place is known)."""
        entry = self._entry(name)
        for level, messages in (("error", errors), ("warning", warnings)):
            for message in messages:
                place = {k: v for k in PLACE if (v := getattr(message, k, None))}
                entry["findings"].append({"level": level, **place, "message": str(message)})
                if level == "error":
                    entry["status"] = FAILED

    def skipped(self, name: str, reason: str) -> None:
        self._entry(name).update(status=SKIPPED, reason=reason)

    def ignored(self, name: str, exemptions: list[dict]) -> None:
        """The exemptions that the author wrote for this check: {file, reason}."""
        self._entry(name)["ignored"] += exemptions

    def add(self, language: str, checks: dict[str, dict]) -> None:
        """The results of the assembler in one language, added to those of the others."""
        self.last = checks
        for name, new in checks.items():
            known = name in self.checks
            entry = self._entry(name)
            entry["findings"] += [{"level": f["level"], "language": language, **f}
                                  for f in new["findings"]]
            entry["ignored"] += [x for x in new["ignored"] if x not in entry["ignored"]]
            if not known or entry["status"] == SKIPPED or new["status"] == FAILED:
                # a check that does not apply to one language ran if it ran in another
                entry["status"] = new["status"]
                entry.pop("reason", None)
                if "reason" in new:
                    entry["reason"] = new["reason"]

    def stopped(self, message: str | None, last: bool) -> None:
        """The build stopped in the assembly of a language, the LAST one or not: a check that
        did not run in every language is not one that ran. MESSAGE is the failure, when no
        check gave it; None for an interruption or a crash."""
        if message and not any(entry["status"] == FAILED for entry in self.checks.values()):
            self.ran("sources", errors=[message])
        for name in TEXT:
            entry = self.checks.get(name)
            if entry and entry["status"] == RAN and not (last and name in self.last):
                entry.update(status=SKIPPED, reason=STOPPED)

    def as_json(self) -> list[dict]:
        """Every check of the list, in its order."""
        out = []
        for name, rule in CHECKS.items():
            entry = self.checks.get(name, {"status": SKIPPED, "reason": STOPPED,
                                           "findings": [], "ignored": []})
            out.append({"name": name, "rule": rule, "status": entry["status"],
                        **({"reason": entry["reason"]} if "reason" in entry else {}),
                        "findings": entry["findings"],
                        **({"ignored": entry["ignored"]} if entry["ignored"] else {})})
        return out
