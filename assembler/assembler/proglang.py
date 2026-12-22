"""Programming languages of a practical work.

A multi-language practical work is written once. Its executable cells are grouped in a
`.code` div, one cell per declared language; the inline mentions of code use a `.code`
span of the same shape. `select_source` materializes the source of one language: it is
the input Quarto executes, never a file the author copies by hand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SUPPORTED = {"julia", "python"}


class ProgrammingLanguageError(ValueError):
    """The declaration or the source of the programming languages is invalid."""


@dataclass
class _Fence:
    indent: str
    fence: str
    language: str | None
    executable: bool


@dataclass
class _Cell:
    language: str
    start: int
    end: int


def _error(file: str, line: int, message: str) -> ProgrammingLanguageError:
    return ProgrammingLanguageError(f"{file}:{line}: {message}")


def declared(value, file: str) -> list[str]:
    """The declared programming languages of a practical work ( Julia by default)."""
    if value is None:
        return ["julia"]
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise ProgrammingLanguageError(f"{file}: programming-languages must be a list of names")
    if not value:
        raise ProgrammingLanguageError(f"{file}: programming-languages must have at least one language")
    seen = set()
    for language in value:
        if language in seen:
            raise ProgrammingLanguageError(f"{file}: programming-languages has {language} twice")
        seen.add(language)
        if language not in SUPPORTED:
            raise ProgrammingLanguageError(f"{file}: unknown programming language {language!r}")
    return list(value)


def _code_fence(line: str) -> _Fence | None:
    m = re.match(r"^(\s*)(`{3,}|~{3,})\{([^}]*)\}\s*$", line)
    if not m:
        return None
    indent, fence, spec = m.groups()
    first = spec.strip().split(maxsplit=1)[0] if spec.strip() else ""
    if first.startswith("."):
        return _Fence(indent, fence, None, False)
    if not re.fullmatch(r"[A-Za-z][\w-]*", first):
        return _Fence(indent, fence, None, False)
    return _Fence(indent, fence, first, True)


def _div_code(line: str) -> tuple[str, str] | None:
    m = re.match(r"^(\s*)(:{3,})\s*\{([^}]*)\}\s*$", line)
    if not m:
        return None
    indent, fence, spec = m.groups()
    if re.search(r"(?:^|\s)\.code(?:\s|$)", spec):
        return indent, fence
    return None


def _fence_end(lines: list[str], start: int, fence: str) -> int | None:
    char = fence[0]
    size = len(fence)
    close = re.compile(r"^\s*" + re.escape(char) + "{" + str(size) + r",}\s*$")
    for i in range(start + 1, len(lines)):
        if close.match(lines[i]):
            return i
    return None


def _div_end(lines: list[str], start: int, fence: str) -> int | None:
    close = re.compile(r"^\s*:{" + str(len(fence)) + r",}\s*$")
    for i in range(start + 1, len(lines)):
        if close.match(lines[i]):
            return i
    return None


def _parse_group(lines: list[str], start: int, file: str) -> tuple[list[_Cell], int, int]:
    opened = _div_code(lines[start])
    assert opened is not None
    _, fence = opened
    close = _div_end(lines, start, fence)
    if close is None:
        raise _error(file, start + 1, "a .code group is not closed")
    cells: list[_Cell] = []
    extra = []
    i = start + 1
    while i < close:
        found = _code_fence(lines[i])
        if found:
            end = _fence_end(lines, i, found.fence)
            if end is None or end >= close:
                raise _error(file, i + 1, "a code cell of a .code group is not closed")
            if not found.executable or found.language is None:
                extra.append(f"line {i + 1}: a non-executable code block")
            else:
                cells.append(_Cell(found.language, i, end))
            i = end + 1
        else:
            if lines[i].strip():
                extra.append(f"line {i + 1}: {lines[i].strip()}")
            i += 1
    if extra:
        raise _error(file, start + 1, "a .code group contains only its language cells "
                     f"({extra[0]})")
    return cells, close, start + 1


def _check_languages(found: list[str], languages: list[str], file: str, line: int,
                     inline: bool = False) -> None:
    where = "inline .code group" if inline else ".code group"
    for language in found:
        if language not in languages:
            raise _error(file, line, f"{where}: {language} is not declared")
        if found.count(language) != 1:
            raise _error(file, line, f"{where}: {language} appears twice")
    for language in languages:
        if language not in found:
            missing = f"inline .code group: missing {language}" if inline \
                else f".code group: missing {language}"
            raise _error(file, line, missing)


INLINE_GROUP = re.compile(r"\[([^\[\]\n]*)\]\{\.code\}")
INLINE_VARIANT = re.compile(r"`([^`\n]+)`\{\.([A-Za-z][\w-]*)\}")


def _select_inline(line: str, selected: str, languages: list[str], file: str,
                   number: int) -> str:
    """Select the inline code variant of one line; the group stays on one line."""
    if "{.code}" not in line:
        return line

    def replace(match: re.Match) -> str:
        inner = match.group(1)
        variants: list[tuple[str, str]] = []
        pos = 0
        for m in INLINE_VARIANT.finditer(inner):
            if inner[pos:m.start()].strip():
                raise _error(file, number, "inline .code group: only code variants are allowed")
            variants.append((m.group(2), m.group(1)))
            pos = m.end()
        if not variants or inner[pos:].strip():
            raise _error(file, number, "inline .code group: only code variants are allowed")
        _check_languages([x[0] for x in variants], languages, file, number, inline=True)
        return "`" + next(text for language, text in variants if language == selected) + "`"

    out = INLINE_GROUP.sub(replace, line)
    if "{.code}" in out:
        raise _error(file, number, "an inline .code group must stay on one line")
    return out


def select_source(text: str, selected: str, languages: list[str], file: str) -> str:
    """The source of a practical work for one programming language.

    Every `.code` group is replaced by its cell in `selected`; every inline `.code` span by
    its inline code in `selected`. In a multi-language practical work, an executable cell
    outside such a group is rejected: it would exist in one language only.
    """
    if selected not in languages:
        raise ProgrammingLanguageError(f"{file}: {selected} is not one of {languages}")
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    i = 0
    while i < len(lines):
        if _div_code(lines[i]):
            cells, close, number = _parse_group(lines, i, file)
            _check_languages([c.language for c in cells], languages, file, number)
            cell = next(c for c in cells if c.language == selected)
            out.extend(lines[cell.start:cell.end + 1])
            i = close + 1
            continue
        fence = _code_fence(lines[i])
        if fence:
            end = _fence_end(lines, i, fence.fence)
            if end is None:
                raise _error(file, i + 1, "a code cell is not closed")
            if fence.executable and len(languages) > 1:
                raise _error(file, i + 1, f"a {{{fence.language}}} cell outside a .code group")
            out.extend(lines[i:end + 1])
            i = end + 1
            continue
        out.append(_select_inline(lines[i], selected, languages, file, i + 1))
        i += 1
    return "".join(out)


def validate_source(text: str, languages: list[str], file: str) -> None:
    """Validate every selection of a source; the messages point at the original file."""
    for language in languages:
        select_source(text, language, languages, file)
