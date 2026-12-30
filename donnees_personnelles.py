#!/usr/bin/env python3
"""No personal data of students in git (ocourses/.github#2, § 5).

Refuses:
  - the types of files of lists and marks: *.csv, *.tsv, *.xlsx, *.xls, *.ods;
  - the paths of the data of the year: a folder prive/, notes/, emargement/ or rendus/;
  - what looks like a list of students, in any file of text, whatever its name: a header
    with a last name and a first name (or a mark, a student number), an e-mail address
    outside the accepted domains, a student number;
  - in git, a file that is not text (PDF, image, archive, workbook): the check cannot read
    it, so it can say nothing of it.

Usage:
  tools/donnees_personnelles.py             the files tracked by git (CI)
  tools/donnees_personnelles.py --staged    the staged files (pre-commit hook)
  tools/donnees_personnelles.py <path>...   these files or folders (what is about to be
                                            published): the PDFs and images are counted, not
                                            refused, and the libraries of Quarto (site_libs/)
                                            are read only in the formats of TEXT, as their
                                            scripts name their authors

The file .donnees-personnelles.toml, at the root of the repository, has the paths accepted
after a look at them (`autorises`) and the accepted domains (`domaines`). Exit status: 1 if a
file is refused or if git cannot be read, 0 otherwise.

The data of a figure are accepted without that: data/<name>.csv (and its copy for the site) when
code/experiments/<name>.jl computes it, and when it has only numbers under its header. Its
content is read as the others'.

A check does not prove that there is no personal data: it stops the common cases. The rule
is still the one of AGENTS.md: in doubt, do not commit.

The number of files refused is also written in the file that OCOTS_REFUSED names, for
./build test: it goes in out/internal/checks.json without their paths, which may hold a name.
"""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
import sys
import tomllib
import unicodedata
from collections.abc import Iterator
from pathlib import Path

import console

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".donnees-personnelles.toml"

EXTENSIONS = {".csv", ".tsv", ".xlsx", ".xls", ".ods"}
FOLDERS = {"prive", "notes", "emargement", "rendus"}
# read in any case, even with a stray control character
TEXT = {".md", ".qmd", ".tex", ".txt", ".csv", ".tsv", ".jl", ".py", ".toml", ".yml",
        ".yaml", ".json", ".ipynb", ".bib", ".html"}
SUBMODULE, LINK = "160000", "120000"  # the modes of git
# the control characters that a text does not have (it has tabs, ends of lines and of pages,
# and the escape of the colours of a terminal)
CONTROL = re.compile(r"[\x00-\x08\x0e-\x1a\x1c-\x1f]")
UNREADABLE = "not text, the check cannot read it: open it before you accept its path"

# a domain ends with letters: `action@v0.6.0` is not an address
EMAIL = re.compile(r"[\w.+-]+@((?:[\w-]+\.)+[A-Za-z]{2,})\b")
# a student number has 8 digits; `size = 29334381` is a package in a lock file
STUDENT_ID = re.compile(r"(?<![\w.])(?<!\bsize = )2\d{7}(?![\w.])")
# The header of a list: whole cells, a last name and a first name, or a last name and a mark,
# a number, an attendance (not words in a sentence that describes the rule).
NAME = re.compile(r"noms?( de famille)?")
FIRST_NAME = re.compile(r"prenoms?")
LIST_COLUMN = re.compile(r"(notes?([ _].*)?|numeros?[ _]etudiants?|emargement|presents?|"
                         r"presence|groupes?)")
SEPARATORS = re.compile(r"[,;\t|]")


def header_of_list(low: str) -> bool:
    cells = [c.strip(" *_`") for c in SEPARATORS.split(low)]
    has = lambda pattern: any(pattern.fullmatch(c) for c in cells)  # noqa: E731
    return has(NAME) and (has(FIRST_NAME) or has(LIST_COLUMN))


def plain(text: str) -> str:
    """In lower case, without accents: « Prénom » and « prenom » read the same."""
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def load_config() -> dict:
    if CONFIG.exists():
        return tomllib.loads(CONFIG.read_text())
    return {}


def allowed(path: str, config: dict) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in config.get("autorises", []))


def computed(path: str, data: bytes | None, in_git: bool = True) -> bool:
    """The data of a figure: data/<name>.csv, that the script of the same name computes, with
    only numbers under its header. Outside git, also its copy in a folder data/ of the site."""
    p = Path(path)
    if (p.suffix != ".csv" or p.parent.name != "data" or (in_git and len(p.parts) != 2)
            or not (ROOT / "code/experiments" / f"{p.stem}.jl").is_file()):
        return False
    rows = [line for line in (text_of(data or b"") or "").splitlines()
            if line.strip() and not line.startswith("#")]
    return len(rows) > 1 and all(is_number(cell) for row in rows[1:] for cell in row.split(","))


def is_number(cell: str) -> bool:
    try:
        float(cell or "nan")  # an empty cell: a value that is missing
    except ValueError:
        return False
    return True


def text_of(data: bytes) -> str | None:
    """The text of a content, None if it is not text. Spreadsheets also export in UTF-16 and
    in the encoding of Windows: both are read."""
    if data.startswith(b"%PDF-"):
        return None
    utf16 = data.startswith((b"\xff\xfe", b"\xfe\xff"))
    for encoding in ("utf-16",) if utf16 else ("utf-8-sig", "latin-1"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        return None if CONTROL.search(text) else text
    return None


def faults_of(path: str, data: bytes | None, config: dict, in_git: bool = True) -> list[str]:
    """The reasons to refuse a file: its PATH in the repository, its content (None for a
    submodule). Outside git, a content that is not text is not one of them."""
    if allowed(path, config):
        return []
    p = Path(path)
    faults = []
    folders = [d for d in p.parts[:-1] if plain(d) in FOLDERS]
    if folders:
        faults.append(f"folder {folders[0]}/: data of the year, kept out of git")
    if p.suffix.lower() in EXTENSIONS and not computed(path, data, in_git):
        faults.append(f"file {p.suffix}: a list or a table of marks")
    known = p.suffix.lower() in TEXT
    if data is None or (not in_git and "site_libs" in p.parts and not known):
        return faults
    text = text_of(data)
    if text is None:
        if in_git:
            faults.append(UNREADABLE)
        if not known:
            return faults
        text = data.decode("utf-8", errors="replace")
    domains = {d.lower() for d in config.get("domaines", [])}
    for n, line in enumerate(text.splitlines(), 1):
        tabular = len(SEPARATORS.findall(line)) >= 2
        if tabular and header_of_list(plain(line)):
            faults.append(f"line {n}: header of a list of names")
        for m in EMAIL.finditer(line):
            if m.group(1).lower() not in domains:
                # without the address: the message ends in the logs of the CI
                faults.append(f"line {n}: e-mail address (domain {m.group(1)})")
        if tabular and STUDENT_ID.search(line):
            faults.append(f"line {n}: student number")
    return faults


class GitError(Exception):
    pass


def git(*args: str) -> bytes:
    """The output of git. A failure stops the check: an empty content would pass as sound."""
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=False)
    if r.returncode != 0:
        raise GitError(f"git {args[0]}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def names(out: bytes) -> list[str]:
    return [os.fsdecode(name) for name in out.split(b"\0") if name]


def index() -> dict[str, tuple[str, str]]:
    """The mode and the identifier of the content of every file of the index."""
    entries = {}
    for line in names(git("ls-files", "--stage", "-z")):
        head, path = line.split("\t", 1)
        mode, blob, _ = head.split()
        entries[path] = (mode, blob)
    return entries


def files_in_git(staged: bool) -> Iterator[tuple[str, bytes | None]]:
    """(path, content) of the staged files, or of all the tracked ones."""
    entries = index()
    # all the changes but the deletions: a link that becomes a file is one
    paths = names(git("diff", "--cached", "--name-only", "--diff-filter=d", "-z")) if staged \
        else list(entries)
    for path in paths:
        mode, blob = entries[path]
        if mode == SUBMODULE:
            yield path, None
        elif staged or mode == LINK or not (ROOT / path).is_file():
            yield path, git("cat-file", "blob", blob)
        else:
            yield path, (ROOT / path).read_bytes()


def files_of(paths: list[str]) -> Iterator[tuple[str, bytes]]:
    """(path, content) of these files and of the files of these folders."""
    for path in map(Path, paths):
        for f in sorted(f for f in path.rglob("*") if f.is_file()) if path.is_dir() else [path]:
            yield f.as_posix(), f.read_bytes()


def check(argv: list[str]) -> int:
    config = load_config()
    in_git = argv in ([], ["--staged"])
    refused = unread = 0
    for path, data in files_in_git(bool(argv)) if in_git else files_of(argv):
        faults = faults_of(path, data, config, in_git)
        if not in_git and text_of(data) is None:
            unread += 1
        if faults:
            refused += 1
            console.error(f"{path}")
            for f in faults[:5]:
                console.error(f"  {f}", prefix=False)
            if len(faults) > 5:
                console.error(f"  … and {len(faults) - 5} more", prefix=False)
    if os.environ.get("OCOTS_REFUSED"):
        Path(os.environ["OCOTS_REFUSED"]).write_text(str(refused))
    if refused:
        print(file=sys.stderr)
        console.error(f"personal data: {refused} file(s) refused. Do not commit them; if there is "
                      "nothing personal in them, add their path to .donnees-personnelles.toml "
                      "(autorises), with the reason.")
        return 1
    console.ok("personal data: nothing suspicious"
               + (f" ({unread} file(s) not read: not text)" if unread else ""))
    return 0


def main(argv: list[str]) -> int:
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    try:
        return check(argv)
    except GitError as e:
        console.error(f"personal data: nothing could be checked, so refused ({e})")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
