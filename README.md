# doc-engine

The build engine shared by the author's documents, courses and articles: one source in `content/`, assembled into a site, PDFs, slides, tutorials and notebooks.

**State: imported, not used by any repository yet.** The code is that of `ocourses/demo-course.dev`, unchanged. Next: a file `build.toml` per repository, then the migration of a first one (ocourses/demo-course.dev#53).

## Layout

| Here | What it is | In a repository that uses it |
|---|---|---|
| `build.py`, `assembler/`, `console.py`, `check_numbering.py`, `search_index.py`, `publish.py`, `tikz2svg.sh` | the commands and the assembler | `tools/` (this repository, as a submodule) |
| `render/` | the pandoc filter, the LaTeX templates, the scripts of the pages | `render/`, copied for now |
| `views/` | the default views | `views/`, copied for now |
| `docs/numbering.md` | the format of `numbering.json`, read by the filter, the search and the checks | |
| `example/` | a minimal host repository: launcher, Quarto files, style | what the repository writes itself |
| `tests/`, `assembler/tests/` | the tests, with a small course | |

The engine finds its host from its own place: it is the folder `tools/` of the repository. It does not run from a clone of its own.

`donnees_personnelles.py` (no personal data of students in git) is here only until it moves to `ocourses/lint`, and the sending part of `publish.py` until it moves to `ocots/publish-tool`.

## Tests

```bash
git submodule update --init
bin/test
```

It needs Python 3.11 or later and Quarto; tests that need a missing tool (node) are skipped. `bin/test --keep` leaves the host repository, to look at it or run its `./build`.

## License

[MIT](LICENSE). Third-party files keep theirs: the logos of Julia (CC BY-NC-SA 4.0) and Python (trademark policy of the Python Software Foundation), see [`render/assets/langs/LICENSE.md`](render/assets/langs/LICENSE.md).
