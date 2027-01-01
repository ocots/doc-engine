# doc-engine

The build engine shared by the author's documents, courses and articles: one source in `content/`, assembled into a site, PDFs, slides, tutorials, exams and notebooks.

**Used by** `ocourses/demo-course.dev`, the model course, from which the code comes. The courses and the research works that follow will use it too.

To write the text of a document, read [`docs/writing.md`](docs/writing.md). To bring a LaTeX document here, read [`docs/porting.md`](docs/porting.md).

## Start a repository

From a clone of this one, at a published version:

```bash
bin/new ../my-course.dev --kind course      # or --kind document, for research
```

It copies the example into this folder, writes the title and the addresses, adds the submodules, turns on the hook that refuses personal data, and stops before the first commit. It never writes on GitHub: creating the private repository and the public one is up to you ([how](docs/porting.md#the-two-repositories)).

- `--title "My course"` and `--repository owner/my-course` (the public repository) replace what it takes from the name of the folder and from the kind.
- The engine is at the version of the clone, the style at the one that this version is tested with, and the other submodules at their last published version.

## In a repository that uses it

This repository is the submodule `tools/`: the engine finds its host from its own place, and does not run from a clone of its own. The host writes:

| File | What it is |
|---|---|
| `build.toml` | the steps and checks that are on (below) |
| `build` | the launcher, as in [`example/build`](example/build) |
| `content/` | the document; `content/metadata.toml` says what it is (title, language, main PDF) |
| `render/_quarto.yml`, `_quarto-review.yml`, `_slides.yml` | its Quarto project, as in [`example/render`](example/render); a style sheet of its own (`render/*.scss`) is optional, and goes at the end of the themes; `render/ocots-style` is the submodule design-tokens |
| `views/<name>.toml` | optional: replaces the view of the engine of that name, or adds one |

The filter, the LaTeX templates and the scripts of the pages are installed by the assembler in `render/engine/`, which git ignores: `_quarto.yml` names them there (`engine/filters/ocots.lua`, which loads its modules, one per subject, from `engine/filters/ocots/`).

### `build.toml`

```toml
schema = 1

[steps]
lean = false            # lean/: proofs checked by every build
julia = false           # code/: its tests in ./build test (with code/Project.toml), its experiments in ./build data

[checks]
personal-data = true    # ./build test and the publication refuse personal data
```

Every key is required: a check is off because the file says so, never because a line was forgotten. The Julia of the notebooks is not a step: a practical work declares its languages.

### In its CI

The action [`actions/setup`](actions/setup/action.yml) installs what `./build` needs. Called from the submodule, it has the version that the repository pins:

```yaml
- uses: actions/checkout@v7
  with:
    submodules: true
- uses: ./tools/actions/setup
- run: ./build test
```

- Python and Quarto are always installed; Lean and Julia only when `build.toml` turns them on. A missing or wrong `build.toml` stops the job.
- `practical-works: "true"`, for a job that runs the practical works or builds the site, adds uv, LaTeX and `pdftocairo`, and Julia when a practical work has a `Project.toml`.
- The status of the Lean library is kept between runs, in the cache of GitHub. While no Lean source, nor the program that checks them, has changed, `./build` reads it, and neither Lean nor Mathlib is installed: a job that calls `lake` or `./build lean` itself must install Lean. A change, even of one file, has the whole library checked again. A pull request finds the status of its own runs and of those of `main`.
- The version of Julia is `julia` in `content/metadata.toml`, as for the build. It is required when Julia is installed.

When the workflow runs (events, labels) stays in the repository: an action only starts once its job has.

### Models and counter-models

A statement names the hypotheses that a counter-model may drop; an example says what it is for the statement:

```markdown
::: {#thm:monotone lean="Suites.monotone_bornee_converge"}
Every [increasing]{.hyp name="increasing"} and [bounded]{.hyp name="bounded"} sequence converges.
:::

::: {#exa:integers of="thm:monotone" drops="bounded" place="collection" lean="Suites.integers"}
### The integers
The sequence $u_n = n$ is increasing, but it is not bounded: it diverges.
:::
```

- `of` alone is a model; with `drops`, a counter-model, without that hypothesis. The build checks that both exist, in the same file.
- `place="prose"` (default): an ordinary example of the text, also in "Explorer", under its statement. `place="collection"`: in "Explorer" and on the page "Formalisation" only, without a number.
- `lean` is optional: the declaration must be a named theorem, not an `example`. Whether it says the same thing as the text is for the review.

### Checks of the statements

A counterexample or a numerical check of a statement is a script of `code/checks/`, named after its label (`def:tir` is `def-tir.jl`), which fails when its claim is false ([open documents](https://github.com/ocots/agent-rules/blob/main/open-documents.md), rule `VRF`). `./build checks` runs them all, each in its own process, a few at a time; `./build checks tir` only those whose name contains `tir`. A failing script is shown with its output and the command stops with an error, as it does when nothing matches. A script whose name is not the label of a statement or a section is reported. `common.jl` is shared by the others and not run. A course without the folder has nothing to run: that is no error. One that still has the older name `code/verifications` is told to rename it. The command needs only Julia, whatever `[steps] julia` says, unless the folder has a `Project.toml`, which it instantiates first.

`./build data` runs the scripts of `code/experiments/`, which write the tables of `data/`. `./build data --check` says whether `data/` still matches them, and changes nothing: it runs them in a copy of `code/`, next to an empty `data/`, and compares text exactly and numbers within a tolerance. It names the file, the column and the largest difference, and stops with an error when a table differs, when no script writes it, or when a script fails. A script must find `data/` from its own place (`@__DIR__`) or from its folder, where it is run. The tolerance is `rtol = 1e-8` and `atol = 1e-12`; a random or chaotic computation states its own in a table `[check]` of `data/<name>.toml`, for `data/<name>.csv`. If the script writes that file, it must write the table too. The command needs Julia, whatever `[steps] julia` says.

### Pages too wide for a phone

A formula, a table or a figure that is too wide makes the whole page scroll sideways. `./build phone` opens every page of the built site (`./build site` first) in a headless Chrome, in a frame 390 wide by 844 high, the screen that `site.md` (WEB20) gives. It reports, for each page that is too wide, the nearest label (or else the last heading before it), the tag and how far it reaches. What scrolls inside its own box, or is clipped by one, is accepted. `./build phone poly` measures only the pages whose path contains `poly`. The exit code is 1 when a page is too wide or could not be measured. It needs Chrome (`CHROME`, or the usual places); without one it says that it was **skipped**, never that the pages passed. It is not a part of `./build test`: it takes a minute or two.

### What a reader can redo

`publish.py` puts in the tree to publish the Lean library, a page `REPRODUCE.md`, a script `./reproduce` that runs its commands, and issue forms ([open documents](https://github.com/ocots/agent-rules/blob/main/open-documents.md), rules `RPR` and `CTB`). All of it is computed, except what the last full run took:

```toml
[reproduce.lean]            # content/metadata.toml; also [reproduce.code], for the practical works
date = 2026-12-22           # every key is optional
machine = "a laptop, 16 GB"
time = "2 min"
download = "500 MB"
disk = "7 GB"
```

The message that invites the readers to contribute is generated as soon as `content/metadata.toml` has a `repository`.

## Layout

| Here | What it is |
|---|---|
| `build.py` | the command line and what it builds: assembly, figures, PDFs, notebooks, sites |
| `host.py` | what `build.py` and the three modules below share: the folders and the languages of the host repository, the commands it runs, the messages |
| `environments.py`, `lean_library.py`, `server.py` | the Python and Julia environments of the practical works; the Lean library and its status; `./build serve` |
| `reproducible.py` | what makes two builds give the same notebooks and archives (for the PDFs, `render/templates/reproducible.tex`) |
| `settings.py`, `assembler/`, `report.py`, `console.py`, `check_numbering.py`, `search_index.py`, `publish.py`, `reproduce.py`, `verify.py`, `phone.py`, `tikz2svg.sh` | the other commands and the assembler |
| `actions/setup/` | what the CI of a host repository installs |
| `render/` | the pandoc filter, the LaTeX templates, the scripts of the pages |
| `lean/query.lean` | the status of the declarations of a Lean library, for `./build lean` |
| `views/` | the default views |
| `publication/` | what the public repository receives as it is: the script `reproduce`, the issue forms |
| `docs/writing.md` | the guide for the person who writes: every block, with an example |
| `docs/porting.md` | the guide to port a LaTeX document: the two repositories, what Pandoc converts, what is rewritten |
| `docs/resources.md` | the notations, the bibliography and the index: what the reader gets |
| `docs/programming-languages.md` | the practical works in Julia and Python: the pages, the archives, the environments |
| `docs/lean.md` | Lean: the toolchain, the store shared by the clones, what the PDF shows |
| `docs/numbering.md` | the format of `numbering.json`, read by the filter, the search and the checks |
| `docs/checks.md` | the format of `checks.json`, what each check of `./build test` found, read by the audits |
| `example/`, `kinds/` | what a new repository starts with: a short chapter, its settings, its CI, its hook. `example/` has what every document shares; `kinds/course/` and `kinds/document/` what differs (the metadata, `AGENTS.md`, a tutorial for a course), to copy over it |
| `bin/new`, `bin/test` | start a repository; run the tests of the engine. Both copy the example with `bin/starting_point.py` |
| `tests/`, `assembler/tests/` | the tests, with a small course |

`donnees_personnelles.py` refuses the personal data of students in git, and every file that it cannot read (a PDF, an image) unless `.donnees-personnelles.toml` accepts its path. A repository runs it in its CI and in a pre-commit hook, `.githooks/pre-commit`; `./build` says when a clone has not turned the hook on.

`publish.py` builds the public edition, checks it, and puts it in `out/publication/`: that folder holds a tree that passed the checks, or does not exist. A refused tree stays in `out/publication-unverified/`. Nothing is sent from here: [`ocots/publish-tool`](https://github.com/ocots/publish-tool) takes the folder to the public repository, by a pull request (`construit = true`).

## Tests

```bash
git submodule update --init
bin/test
```

It needs Python 3.11 or later and Quarto; the live progress of `./build` is tested when `rich` is installed; tests that need a missing tool (node, the Lean toolchain of `tests/lean`) are skipped, and nothing is installed. `bin/test --keep` leaves the host repository, to look at it or run its `./build`; `bin/test --host DIR` only makes it, in `DIR`.

These tests are not run again by the repositories that use the engine: `./build test` checks there what depends on the repository (its style sheets and Quarto files, its personal data, its languages, its computations and proofs).

## License

[MIT](LICENSE). Third-party files keep theirs: the logos of Julia (CC BY-NC-SA 4.0) and Python (trademark policy of the Python Software Foundation), see [`render/assets/langs/LICENSE.md`](render/assets/langs/LICENSE.md).
