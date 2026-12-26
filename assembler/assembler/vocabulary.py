"""The words of the engine in a source, and the misspelt ones.

Pandoc accepts any class and any attribute: a misspelt one is not an error for it, and its
block becomes plain text, silently. A word close to one of the engine is refused, with the word
to write. The other words are left alone: they belong to Quarto (`.column`, `width=`) or to the
author.
"""

from __future__ import annotations

from collections.abc import Iterable

ATTRIBUTES = frozenset({
    "about", "activity", "calculator", "documents", "drops", "duration", "entry", "exercise",
    "include", "lean", "name", "of", "place", "points", "proof", "proof-of", "simplifies",
    "solution-of", "synonyms", "variant",
})
CLASSES = frozenset({
    "answer", "bonus", "code", "flash", "further", "hyp", "idea", "idx", "idxdef",
    "instructions", "invite", "objectives", "opening", "quiz", "skills",
})


def distance(a: str, b: str) -> int:
    """The number of letters added, removed, replaced or exchanged with the next one."""
    before, row = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, before, row = before, row, [i]
        for j, y in enumerate(b, 1):
            best = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                best = min(best, last[j - 2] + 1)
            row.append(best)
    return row[-1]


def closest(word: str, known: Iterable[str]) -> str | None:
    """The known word of which `word` is a misspelling, if any; None for a known word. One
    fault is allowed, two in a long word; words of one or two letters are not compared."""
    known = sorted(known)
    if word in known or len(word) < 3:
        return None
    plain = word.lower().replace("_", "-")
    found = [(d, k) for k in known if len(k) > 2
             and (d := distance(plain, k)) <= (2 if min(len(k), len(plain)) > 7 else 1)
             # a word of three letters is close to many others: same length only
             and (len(k) > 3 or len(plain) == len(k))]
    return min(found)[1] if found else None


def hint(word: str, known: Iterable[str]) -> str:
    """The end of a message about an unknown word: what to write instead."""
    near = closest(word, known)
    return f"did you mean '{near}'?" if near else f"known: {', '.join(sorted(known))}"


def misspelt(classes: list[str], attributes: Iterable[str]) -> str | None:
    """What is wrong with the first misspelt class or attribute of a block, if any."""
    for what, words, known in (("class", classes, CLASSES),
                               ("attribute", attributes, ATTRIBUTES)):
        for word in words:
            if near := closest(word, known):
                return f"unknown {what} '{word}': did you mean '{near}'?"
    return None
