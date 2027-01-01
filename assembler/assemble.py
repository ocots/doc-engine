#!/usr/bin/env python3
"""Assemble the publication: number the tree once, decide what each view shows, check.

Usage: tools/assembler/assemble.py [--edition dev|public] [--language <code>]
       [--output-dir <dir>] [--review]
                                   [--messages <file>] [--lean out/internal/lean/status.json]

Reads content/, the views (its own and those of the engine) and the status of the Lean declarations, writes the assembly of
this edition and language in out/internal/assembly/<edition>/<language>/ and the generated
pages of render/. Exits with status 1 on any error; warnings are printed and kept for
the review build of the site.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import console  # noqa: E402
from assembler import activities, contents, contribute, engine, home, lean  # noqa: E402
from assembler import checks  # noqa: E402
from assembler import status as work_status  # noqa: E402
from assembler.contribute import Means  # noqa: E402
from assembler.figures import figure_files, unused_files  # noqa: E402
from assembler.lang import KINDS, NAMES, NATIVE, words  # noqa: E402
from assembler.license import load as load_license  # noqa: E402
from assembler.notations import load as load_notations  # noqa: E402
from assembler.outputs import write_assembly, write_render  # noqa: E402
from assembler import free_pages  # noqa: E402
from assembler import resources as course_resources  # noqa: E402
from assembler.tree import AssemblyError, build_tree  # noqa: E402
from assembler.vocabulary import closest  # noqa: E402
from assembler.views import check_references, decide_all, load_view  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def read_toml(root: Path, name: str) -> dict:
    """A TOML file of content/; one that cannot be read is named."""
    try:
        return tomllib.loads((root / "content" / name).read_text())
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"content/{name}: {e}") from None


# The keys of metadata.toml that the engine reads: a key close to one of them is misspelt. An
# unknown one is left alone: a repository may have keys of its own.
METADATA = {
    "title", "subtitle", "venue", "short-title", "abstract", "about", "language", "translations",
    "division", "pdf", "year", "institution", "repository", "site", "julia", "logo",
    "illustration", "model", "author", "license", "reproduce", "conventions", "kind",
}


def check_metadata(meta: dict) -> None:
    """What the engine needs of metadata.toml, and its misspelt keys."""
    where = "content/metadata.toml"
    for name, table in [("", meta), *((f"[{k}] ", v) for k, v in meta.items()
                                      if k in NAMES and isinstance(v, dict))]:
        for key in table:
            if near := closest(key, METADATA):
                raise ValueError(f"{where}: {name}unknown key '{key}': did you mean '{near}'?")
    if not isinstance(meta.get("title"), str) or not meta["title"].strip():
        raise ValueError(f'{where}: title is missing (title = "...")')
    if meta.get("kind", "course") not in KINDS:
        raise ValueError(f"{where}: kind: {meta['kind']!r} is not one of "
                         + ", ".join(f'"{k}"' for k in KINDS))
    authors = meta.get("author", [])
    if not isinstance(authors, list) or not all(isinstance(a, dict) for a in authors):
        raise ValueError(f"{where}: an author is declared by [[author]], with two brackets")
    for i, author in enumerate(authors, 1):
        if not isinstance(author.get("name"), str) or not author["name"].strip():
            raise ValueError(f'{where}: [[author]] number {i}: name is missing (name = "...")')
    translations = meta.get("translations", [])
    if not isinstance(translations, list):
        raise ValueError(f'{where}: translations is a list of languages (["fr"]), not '
                         f"{translations!r}")
    for code in translations:
        if code not in NAMES:
            raise ValueError(f"{where}: translations: {code!r} is not one of "
                             + ", ".join(sorted(NAMES)))


def languages(meta: dict, language: str | None) -> dict:
    """The metadata in one language: the course is written in `language`; `translations`
    lists the other languages; a table [<code>] gives the title, subtitle... translated."""
    original = meta.get("language", "en")
    translations = meta.get("translations", [])
    language = language or original
    if language != original and language not in translations:
        raise ValueError(f"content/metadata.toml: '{language}' is not the language of the "
                         f"course ({original}) nor one of its translations")
    out = {k: v for k, v in meta.items() if k not in translations}
    if language != original:
        out |= meta.get(language, {})
    out |= {"language": language, "original-language": original,
            "translations": translations}
    return out


def alternates(meta: dict, root: Path | None = None) -> list[dict]:
    """The other languages of the site, with the path from a page to the same page in each:
    the original language at the root, a translation in <code>/. `missing`: the pages that
    a language does not have, those of the activities when none has a title in it."""
    here = "" if meta["language"] == meta["original-language"] else "../"
    def missing(code: str) -> dict:
        without = root is not None and not activities.load(root, code)
        return {"missing": [f"{activities.FOLDER}.html"]} if without else {}

    return [{"language": code, "name": NATIVE.get(code, code),
             "prefix": here + ("" if code == meta["original-language"] else f"{code}/"),
             **missing(code)}
            for code in [meta["original-language"], *meta["translations"]]
            if code != meta["language"]]


def untranslated(tree, meta: dict, root: Path = ROOT, pages=()) -> list[str]:
    """The files without their translation: a warning, not an error (they are given in their
    original language, with a note), on the page of the file in the review build."""
    from assembler.tree import Warning_, translated
    out = []
    for code in meta["translations"]:
        for f in tree.files:
            name = translated(f["file"], code)
            if not (root / "content" / name).exists():
                out.append(Warning_(f"{code}: content/{f['file']} is not translated "
                                    f"(content/{name}): given in {meta['language']}",
                                    f.get("page"), code, f"content/{f['file']}"))
            if f.get("slides") and not (root / "content" / translated(f["slides"], code)).exists():
                out.append(Warning_(f"{code}: content/{f['slides']} is not translated "
                                    f"(content/{translated(f['slides'], code)}): given in "
                                    f"{meta['language']}", "slides.html", code,
                                    f"content/{f['slides']}"))
        if (root / "content/journal.md").exists() and not (
                root / "content" / translated("journal.md", code)).exists():
            out.append(Warning_(f"{code}: content/journal.md is not translated "
                                f"(content/{translated('journal.md', code)})", "journal.html",
                                code, "content/journal.md"))
        for page in pages:
            name = translated(page.file, code)
            if not (root / "content" / name).exists():
                out.append(Warning_(f"{code}: content/{page.file} is not translated "
                                    f"(content/{name}): given in {meta['language']}",
                                    f"{page.name}.html", code, f"content/{page.file}"))
    return out


def write_messages(path: Path, warnings: list[str], results: checks.Results,
                   summary: str = "") -> None:
    """What ./build says of this assembly: the warnings, and the summary once it is done; and
    what each check found, for out/internal/checks.json."""
    path.write_text(json.dumps({"summary": summary, "checks": results.checks, "warnings": [
        {"text": str(w), **({"untranslated": w.untranslated, "file": w.file}
                            if getattr(w, "untranslated", None) else {})}
        for w in warnings]}, ensure_ascii=False))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--edition", choices=["dev", "public"], default="dev")
    parser.add_argument("--language", help="a language of content/metadata.toml: its "
                        "language (the default) or one of its translations")
    parser.add_argument("--root", type=Path, default=ROOT,
                        help="the repository of the course (the tests give a course of theirs)")
    parser.add_argument("--assembly-dir", type=Path, default=None,
                        help="where the assembly is written (default: "
                        "out/internal/assembly/<edition>/<language>)")
    parser.add_argument("--lean", type=Path, default=None,
                        help="status of the Lean declarations (default: "
                        "out/internal/lean/status.json, written by ./build lean)")
    parser.add_argument("--output-dir", default="_site",
                        help="where Quarto writes the site, in render/ (./build chooses it)")
    parser.add_argument("--review", action="store_true",
                        help="the review build of the site: its title says so")
    parser.add_argument("--messages", type=Path, default=None,
                        help="write the warnings and the summary in this JSON file instead of "
                        "printing them (./build gives them once, at its end)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    args.lean = args.lean or root / "out/internal/lean/status.json"
    results = checks.Results()

    try:
        structure = read_toml(root, "structure.toml")
        meta = read_toml(root, "metadata.toml")
        check_metadata(meta)
        meta = languages(meta, args.language)
        notations = root / "content/notations.toml"
        entries = load_notations(notations, meta["language"]) if notations.exists() else []
        games = activities.load(root, meta["language"])
        license = load_license(root, meta)
        lang = words(meta["language"], meta.get("kind", "course"))
        lang["alternates"] = alternates(meta, root)
        tree = build_tree(root, structure, args.edition, lang["names"],
                          meta.get("division", "section"),
                          None if meta["language"] == meta["original-language"]
                          else meta["language"])
        pages = free_pages.load(root, structure, args.edition, meta["language"],
                                meta["original-language"])
        views = {p.stem: load_view(p) for p in engine.view_files(
            root, meta.get("pdf", "poly"), {f["kind"] for f in tree.files})}
    except (AssemblyError, ValueError) as e:
        console.error(f"{e}")
        if args.messages:
            results.ran("sources", errors=[str(e)])
            write_messages(args.messages, [], results)
        return 1
    results.ran("sources")

    errors: list[str] = []
    warnings: list[str] = []

    def found(check: str, warns: list[str] = (), errs: list[str] = ()) -> None:
        """What a check found, in the order in which it is said."""
        results.ran(check, warns, errs)
        warnings.extend(warns)
        errors.extend(errs)

    found("references", errs=check_references(tree))
    found("activities", errs=activities.placed(root, tree))
    if args.edition == "dev":  # the public edition may leave out the statement of a draft
        found("activities", errs=activities.unknown(games, tree))
    # The status of the build: the stage of a research work (oresearchlab conventions, STA),
    # when it declares the conventions it follows; otherwise the version and the year of a
    # course (assembler/version.py).
    if "conventions" in meta:
        status, errs, warns = work_status.load(root, meta)
    else:
        from assembler import version as course_version
        status, errs, warns = course_version.load(root, meta)
    found("version", warns, errs)
    # the pins of the shared pieces, for the about page of the site and the notice of
    # the poly (assembler/about.py, issue #68)
    from assembler import about as about_mod
    about, warns = about_mod.load(root, meta)
    found("pins", warns)
    lean_status = lean.load_status(args.lean)
    lean_links, errs = lean.link(tree.bricks, lean_status)
    about.means = Means(lean=bool(lean_links), models=any(b.of for b in tree.bricks),
                        code=any(f["kind"] == "tp" for f in tree.files))
    if lean_status or errs:
        found("lean-links", errs=errs + (lean.check_library(lean_status) if lean_status else []))
    else:
        results.skipped("lean-links", "no Lean library")
    if args.edition == "dev":  # the rules of the writing conventions, for the review build
        from assembler import conventions
        said = conventions.check(tree)
        for name in ("boxes-in-a-row", "remarks-in-a-row"):
            rule = checks.CHECKS[name]
            results.ran(name, [w for w in said if w.startswith(f"{rule} ")])
            results.ignored(name, conventions.exemptions(tree, rule))
        warnings += said  # in the order of the text
        found("activities", activities.not_placed(games, tree))
        from assembler.index_check import check as index_entries
        found("index", index_entries(root, tree))
        found("home-cards", home.cut(root, tree))
    if meta["language"] == meta["original-language"]:
        if meta["translations"]:
            found("translations", untranslated(tree, meta, root, pages))
        else:
            results.skipped("translations", "no translation in content/metadata.toml")
    if args.edition == "dev":  # the public edition may leave out the figures of drafts
        cards = [figure_files(root, f["picture"]) for f in tree.files
                 if f.get("picture", "").startswith("fig:")]
        found("unused-files",
              unused_files(root, [b.figure for b in tree.bricks if b.figure] + cards))
        if lean_status:
            found("lean-links", lean.unlinked_modules(tree.bricks, lean_status))
    decisions = {}
    for name, view in views.items():
        decisions[name], errs, warns = decide_all(view, tree)
        found("views", warns, errs)
    # the chapters with slides of their own: the bricks they include (assembler/slides.py)
    from assembler import slides as chapter_slides
    try:
        for f in tree.files:
            if f.get("slides-of"):
                chapter_slides.check_translation(root, f["slides-of"], f["slides"])
        included, errs = chapter_slides.read_slides(root, tree)
    except AssemblyError as e:
        included, errs = {}, [str(e)]
    found("slides", errs=errs)
    if "slides" in decisions:
        chapter_slides.decide(decisions["slides"], tree, included)
    shared = course_resources.Resources(free_pages=pages)
    if not errors:  # the bibliography and the index read a tree without errors
        try:
            shared.references = course_resources.references(root, tree, meta["language"])
            results.ran("bibliography")
        except AssemblyError as e:
            found("bibliography", errs=[str(e)])
        shared.marks = course_resources.index_marks(root, tree, decisions.get("site", {}))
        shared.index = course_resources.index_markdown(shared.marks, lang["strings"]["symbols"])
        shared.notations = course_resources.notations_markdown(
            entries, lang["strings"]["notations-intro"]) if entries else ""
        shared.contents = contents.contents_markdown(
            root, tree, lang["names"], meta.get("division", "section") == "chapter")
        shared.activity_list = activities.numbering(games, tree, meta)
        shared.activities = activities.markdown(
            games, tree, lang["names"], lang["strings"], meta.get("division", "section"))
        shared.formalisation = lean.page_markdown(tree, lean_links, lean_status, lang["strings"],
                                                  decisions.get("site"),
                                                  meta.get("repository", ""),
                                                  meta["language"], meta["original-language"])
    if args.messages:
        write_messages(args.messages, warnings, results)
    else:
        for w in warnings:
            console.warning(f"{w}")
    for e in errors:
        console.error(f"{e}")
    if errors:
        return 1

    assembly = args.assembly_dir or (
        root / "out/internal/assembly" / args.edition / meta["language"])
    if not assembly.is_absolute():
        assembly = root / assembly
    assembly.mkdir(parents=True, exist_ok=True)
    for name in ("documents.json", "numbering.json", "references.json", "review.json",
                 "status.json"):
        (assembly / name).unlink(missing_ok=True)
    for old_view in assembly.glob("view-*.json"):
        old_view.unlink()
    write_assembly(assembly, tree, views, decisions, warnings,
                   lean_links, lean.summary(lean_status) if lean_links else {}, status, lang,
                   shared, contribute.discuss(meta, status), contribute.site_address(meta))
    assembly_rel = Path(os.path.relpath(assembly, root / "render")).as_posix()
    engine.install(root / "render")
    try:
        write_render(root, assembly, assembly_rel, tree, meta, status,
                     style=args.edition == "dev", output_dir=args.output_dir,
                     review=args.review, edition=args.edition, about=about, license=license,
                     resources=shared)
    except AssemblyError as e:  # a file that a page needs: a logo, an illustration
        console.error(f"{e}")
        if args.messages:
            results.ran("pages", errors=[str(e)])
            write_messages(args.messages, warnings, results)
        return 1
    results.ran("pages")
    n = sum(1 for b in tree.bricks)
    msg = (f"assembled {args.edition}: {len(tree.files)} files, {n} bricks, "
           f"{len(tree.entries)} labels, {len(views)} views, {len(warnings)} warnings"
           + (f"; {status.label.lower()}{' ' + status.version if status.version else ''}"
              if status else ""))
    if args.messages:
        write_messages(args.messages, warnings, results, msg)
    else:
        console.ok(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
