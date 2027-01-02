# Changelog

One section per version, the most recent first. The section "Unreleased" collects the changes of the pull requests; it becomes `## vX.Y.Z — YYYY-MM-DD` in the pull request that releases the version, and merging that pull request tags it.

## v0.48.1 — 2027-01-02

### Fixed

- Binder gets the version of Python that the practical works ask for (`binder/runtime.txt`, from `requires-python`). It took its own default, 3.10, for which the locked packages of a practical work in Python 3.11 do not exist; the image, shared by both languages, could not be built. Tests: `tests/test_publish.py`.

---

## v0.48.0 — 2027-01-02

### Added

- The notebook of a practical work starts with a cell for Colab (`colab.py`), which opens the notebook alone: it downloads the other files of the folder from the public repository and installs the Python packages that Colab lacks. It does nothing elsewhere. Tests: `tests/test_reproducible.py`.

### Changed

- **Visible change**: the page of a practical work offers its archive, no longer the notebook alone, which misses the files beside it. The notebook stays on the site and in the public repository. Test: `tests/test_filtre.py`.

### Fixed

- The archive of a practical work holds no `__pycache__`, `.ipynb_checkpoints` nor `.DS_Store`, and no `.py` file for Julia nor `.jl` file for Python. Test: `tests/test_reproducible.py`.

---

## v0.47.0 — 2027-01-01

### Changed

- **CI**: `actions/setup` keeps the status of the Lean library between runs. A job whose Lean sources were already checked installs neither Lean nor Mathlib, and does not need to free its disk; any change of a Lean source, of the pinned versions or of `lean_library.py` has the whole library checked again. In such a job `lake` is not there: a workflow that calls it, or `./build lean`, must install Lean itself. Fixes #177. Tests: `tests/test_ci_setup.py`, and the job `setup (lean, already checked)`.

### Removed

- **CI**: `actions/setup` no longer keeps the packages of Julia and uv between runs. Each run of Julia wrote a new entry of 22 MB, and each pull request one of 48 MB for uv, for no gain of time; they took most of the cache of a course. The entries already there stay until GitHub needs the room, or `gh cache delete`. Fixes #178. Tests: `tests/test_ci_setup.py`.

---

## v0.46.0 — 2027-01-01

### Added

- `./build data --check` says whether `data/` still matches the scripts of `code/experiments/`. It runs them away from `data/`, which it never changes, and compares each table: text exactly, numbers within `rtol = 1e-8` and `atol = 1e-12`, or the table `[check]` of `data/<name>.toml`. It names the file, the column and the largest difference, a table that no script writes, a new one, and a script that fails; exit code 1 in these cases. It runs whatever `[steps] julia` says. `./build data` does not change. Fixes #134. Tests: `tests/test_data_check.py`.

### Fixed

- The cells of a practical work in Python always run in a new kernel, of its own environment. Quarto keeps the kernel of a file for some minutes: a page rendered by hand just before the build, or by an engine older than v0.42.1, could leave one that runs another Python, and the build took it. The notebooks and the pages of the site are rendered with `--no-execute-daemon`; Julia does not change. Fixes #172. Tests: `tests/jupyter/test_kernel.py` (the real Quarto and Jupyter, in its own job), `tests/test_verrou_python.py`, `tests/test_site_resources.py`.
- **Visible change**: on the page "Activities", an activity about a statement of a practical work, a tutorial or an exam is under the name of that document ("TP 5. ..."), no longer "Chapitre 5. ..." (or "Section 5. ..."). The titles of the chapters do not change. An activity about a statement of the supplement is listed once, under its own chapter, no longer under each chapter of the supplement. Tests: `assembler/tests/test_activities.py`.

---

## v0.45.1 — 2027-01-01

### Fixed

- **CI**: `actions/setup` frees the disk of the runner (.NET, Android, Haskell, Swift, CodeQL) when a job has both Lean and the practical works, and prints the free space before and after. The job ran out of disk. Nothing changes for the other jobs, nor on a runner that GitHub does not host. For #166. Tests: `tests/test_ci_setup.py`, and a case of the job `setup`.

---

## v0.45.0 — 2027-01-01

### Added

- **Visible change**: `./build phone` finds what makes a page of the built site wider than the screen of a phone. It opens each page in a headless Chrome, in a frame 390 wide by 844 high, and reports the page, the nearest label, the tag and how far it reaches; what scrolls inside its own box is accepted. `./build phone poly` measures only the pages whose path contains `poly`. Exit code 1 when a page is too wide or could not be measured. Without Chrome it says that it was skipped, never that the pages passed. For #136. Tests: `tests/test_phone.py` (a small program takes the place of the browser) and `tests/browser/test_phone.py` (a real Chrome, in its own job).
- **Visible change**: `./build checks` runs the scripts of `code/checks/`, each of which checks a statement of the course (agent-rules, `VRF`). Each script runs in its own process, a few at a time; those that fail are shown with their output and the command stops with an error, as it does when nothing matches. `./build checks tir` runs only those whose name contains `tir`. A script whose name is not the label of a statement or a section is reported. `common.jl` is shared, not run. A folder that does not exist is not an error. A course that still has `code/verifications` is refused with the command that renames it. It does not depend on `[steps] julia`. For #144. Tests: `tests/test_verify.py`.

---

## v0.44.0 — 2027-01-01

### Fixed

- **Visible change**: the notebooks of a practical work in Python, and their archives, no longer have `metadata.kernelspec.path`, the path of a kernel of the machine that built them (`/Users/<name>/...`). Jupyter finds the kernel by its name; two machines now build the same notebook, byte for byte. `tools/publish.py` refuses a tree with a notebook, or an archive with a notebook, whose metadata has the path of a home folder (macOS, Linux, Windows); the text of a cell is not looked at. `reproducible.number_cells` becomes `reproducible.normalise`. Fixes #168. Tests: `tests/test_reproducible.py`, `tests/test_publish.py`.

---

## v0.43.0 — 2027-01-01

### Fixed

- **Visible change**: `./reproduce code` no longer fails on a practical work whose solutions are not published. Its code has what the student has to write left out, and a test of it raised an error. The script now installs the packages and checks that the code loads (Julia: `Meta.parseall`; Python: `ast.parse`); it runs the code only when the solutions are published. The summary says which was done, and `REPRODUCE.md` gives the same commands. `reproduction/parts.txt` has a fifth column, `run` or `load`, for each notebook. Fixes #162. Tests: `tests/test_reproduce.py`.

---

## v0.42.1 — 2027-01-01

### Fixed

- A page of a practical work in Python runs in the environment of its practical work, even when a kernel `python3` is installed for the user (`~/Library/Jupyter/kernels/python3`): Jupyter took that one first, and a package of the lock could be missing. Tests: `tests/test_verrou_python.py`.

---

## v0.42.0 — 2027-01-01

### Added

- **Visible change**: `[[page]]` in `structure.toml` adds to the site a page that is in no chapter, such as a guide to install the tools of the practical works, in the group "Resources" of the menu ([`docs/writing.md`](docs/writing.md#the-files)). Tests: `tests/test_free_pages.py`.

---

## v0.41.0 — 2026-12-31

### Changed

- **Visible change**: on the site, the menu group "Reference" comes before "Resources", and the table of contents heads "Reference" instead of "Resources", which keeps the PDFs, the slides and the activities. Tests: `tests/test_filtre.py`.

---

## v0.40.0 — 2026-12-31

### Changed

- **Visible change**: in the menu of the site, a tutorial or a practical work shows `TD 1 - <short title>` (the `short` key of its `[[td]]` or `[[tp]]` in `structure.toml`), or `TD 1 - <title>` without it. Tests: `tests/test_filtre.py`.

---

## v0.39.0 — 2026-12-31

### Added

- **Visible change**: `venue` in `metadata.toml` says where the course is given. The PDF prints it above the title on the cover (`\department` of the template), the home page of the site shows it as a paragraph `.ocots-venue` above the status. Tests: `tests/test_filtre.py`.

---

## v0.38.0 — 2026-12-31

### Added

- **Visible change**: a heading may have `short="..."`; the outline "Sur cette page" of the site shows this title, the page and the PDF keep the full one. New script `render/assets/toc-short.html`, which a course loads in `render/_quarto.yml` (`engine/assets/toc-short.html`; `./build` says when it is missing). Tests: `tests/test_toc_short.py`.

---

## v0.37.0 — 2026-12-31

### Changed

- **Visible change**: on the site of a course with parts, the menu has a group "Course" that holds the chapters before the parts, then the parts and their chapters; the parts were groups of the first level. Test: `tests/test_filtre.py`.

---

## v0.36.0 — 2026-12-31

### Added

- **Visible change**: on the site, the title of a reference of the bibliography leads to its DOI (`doi`), or to its address (`url`). Tests: `tests/test_filtre.py`.

### Changed

- **Visible change**: on the site, an entry of the bibliography has three lines: the title, the authors, where it was published. The PDF keeps one line. New classes: `ocots-bib-title`, `ocots-bib-authors`, `ocots-bib-details`. Tests: `tests/test_filtre.py`.
- **Visible change**: a DOI is written `DOI 10.1137/0301006` instead of its full address, on the site and in the PDF; the link is the same. Test: `assembler/tests/test_resources.py`.

### Fixed

- **Visible change**: the bibliography writes "*Nature* 323 (6088)" instead of "*Nature*, 323, (6088)", and gives the series of a book before its volume ("Universitext, vol. 5"); the number of the volume was alone. Test: `assembler/tests/test_resources.py`.

## v0.35.0 — 2026-12-30

### Added

- **Visible change**: the site has a page "Table of contents" (`sommaire.html`), the first of the group "Resources" of the menu: the parts, the chapters and their sections, with the numbers of the PDF, each one a link; the subsections are folded under their section. Test: `tests/test_contents.py`.
- **Visible change**: on the site, the page of a part has, under its text, the cards of its chapters, as on the home page. Test: `tests/test_filtre.py`.
- The build of a PDF warns when the text of a part is longer than its page, which latex-template now shares with the title of the part. Test: `tests/test_build.py`.
- `./build test` writes `out/internal/checks.json`: each check, whether it ran, failed or was skipped and why, and what it found, with the rule of the conventions, the label and the file. An exemption (`ocots-lint: ignore`) is there with its reason. What the terminal shows does not change. Format: `docs/checks.md`. For #133. Tests: `tests/test_checks.py`, `assembler/tests/test_checks.py`.

### Changed

- **Visible change**: in the PDF of a course, the table of contents stops at the sections. The one at the start of each chapter and the bookmarks keep the subsections. A document whose files are sections keeps its table. Test: `tests/test_filtre.py`.

## v0.34.1 — 2026-12-30

### Fixed

- The build no longer warns that an entry of the index is never defined when a theorem, a proposition, a lemma or a corollary has it: a result is stated, not defined. Test: `assembler/tests/test_index_check.py`.

## v0.34.0 — 2026-12-30

### Added

- The build warns about the entries of the index that are probably mistakes: used and never defined, defined at several places, almost the same as another one (case, accents, plural, sort key); and about a chapter without any mark, in a document that has an index. The author decides: nothing stops. For #135. Tests: `assembler/tests/test_index_check.py`.

## v0.33.1 — 2026-12-29

### Fixed

- `./build clean` removed `render/transparents.scss`, a versioned style sheet of a repository: its name matched the generated documents, and the next build of the slides failed. No `.scss` is removed. For ocourses/controle-optimal.dev#11. Test: `tests/test_build.py`.

## v0.33.0 — 2026-12-29

### Added

- `./build test` warns when the first sentence of a chapter or a part is longer than the 240 characters that its card shows on the home page: it was cut without a word. For ocourses/controle-optimal.dev#9. Test: `assembler/tests/test_home.py`.

### Fixed

- **Visible change**: in French, on the site and the web slides, the spaces before « : ; ? ! » and inside « … » do not break, next to a formula too. Such a mark could be alone at the start of a line; the PDFs were right. For ocourses/controle-optimal.dev#9. Test: `tests/test_filtre.py`.

## v0.32.0 — 2026-12-29

### Changed

- **Visible change**: in French, the note of an activity, in the PDF and on the slides, starts with « Sur le site : » instead of « À faire sur le site : ». Shorter, it stays more often on one line with its address, and it says the same as the English one, "On the site:". For ocourses/controle-optimal.dev#8. Test: `tests/test_activites.py`.

## v0.31.0 — 2026-12-29

### Added

- A reference to a title of level 3 that has a label, `### The price {#sec:price}`: `@sec:price` is "Section 1.1.2" in the PDFs, and "Section “The price”" on the site and on the web slides, which do not number it. It was an unknown reference. `numbering.json` has the kind `subsection`, and its field `title`. For ocourses/controle-optimal.dev#6. Tests: `tests/test_filtre.py`, `tests/test_contrat.py`.
- `./build pdf poly` builds only this PDF, or the ones named: `td-1-enonce`, `transparents` for the slides in both formats. The PDFs already built stay. Without a name, every PDF, as before. For ocourses/controle-optimal.dev#6. Tests: `tests/test_build.py`.

### Changed

- The example uses design-tokens v0.33.0 instead of v0.32.0.
- A course may compute the data of a figure with a script without a package: `./build data` runs the scripts of `code/experiments/` without a `Project.toml` when there is none, and `./build test` runs the tests of `code/` only when it has one. The check of personal data accepts `data/<name>.csv`, and its copy on the site, when `code/experiments/<name>.jl` exists and the file has only numbers under its header; its content is still read. For ocourses/controle-optimal.dev#6. Tests: `tests/test_build.py`, `tests/test_donnees_personnelles.py`.

### Fixed

- Slides in PDF: a figure that computes its data in a loop before its `tikzpicture` is in its place. The end of each line of the loop was a space, which pushed the figure to the right, out of the slide, without a message. For ocourses/controle-optimal.dev#6. Test: `tests/test_filtre.py`.
- Two builds at the same time in one folder (`./build pdf` and `./build site`) no longer stop on a missing file: the second one says which command is running, and waits for its end. `./build serve` waits too, and holds the lock during its builds only. For ocourses/controle-optimal.dev#6. Tests: `tests/test_lock.py`.
- A reference after a cross-reference, `@thm:main [@book]`, is "Theorem 1.1.2 [3]": it stopped the build. Both in the same brackets, `[@book; @thm:main]`, are refused by `./build test` too, with the name of the file: only the PDF and the site stopped, on an error of Lua. For ocourses/controle-optimal.dev#6. Tests: `tests/test_filtre.py`.

## v0.30.0 — 2026-12-29

### Added

- A warning for an activity that no chapter places: it is on the page "Activities" only, and a reader of the text does not meet it. For ocourses/controle-optimal.dev#6. Test: `assembler/tests/test_activities.py`.
- A supplement, a second PDF for longer proofs and reminders: `[[supplement]]` in `content/structure.toml`, a table per chapter. Its chapters are numbered A, B, C, and `./build pdf` writes `complements.pdf`. The home page has a button for it and the menu an item; it has no page on the site. The course and the supplement refer to each other with `@label`: "Lemma A.1.2 of the Supplement", with a link to that place. `numbering.json` has the field `supplement`, and the kind `supplement` in `files`. A course without one does not change. For ocourses/controle-optimal.dev#6. Tests: `assembler/tests/test_course.py`, `tests/test_filtre.py`, `tests/test_contrat.py`.

### Changed

- The example uses design-tokens v0.32.0 instead of v0.31.0.
- **Visible change**: with parts (`[[part]]`), the home page has a card per chapter, under the title of its part, instead of a card per part. The title leads to the page of the part, and the first sentence of its file is below it. A part has no `picture` any more. A course without parts does not change. For ocourses/controle-optimal.dev#6. Tests: `assembler/tests/test_home.py`, `tests/test_filtre.py`.
- Chapters outside the parts (`[[section]]`) and parts (`[[part]]`) go together in `content/structure.toml`, for instance an introduction: these chapters come before the parts. It was refused. For ocourses/controle-optimal.dev#6. Tests: `assembler/tests/test_course.py`, `tests/test_filtre.py`.

## v0.29.0 — 2026-12-29

### Added

- The size of a figure on a slide: `::: {include="fig:..." height="45%"}`, a part of the height of the slide, on the web and in the PDF. Without it, nothing changes. The web slides need the version of design-tokens that has `.ocots-figure-sized`. For ocourses/controle-optimal.dev#6. Tests: `assembler/tests/test_slides.py`, `tests/test_filtre.py`.
- `picture` of `content/structure.toml` also for a chapter or a part, and also a figure by its label: `picture = "fig:..."`, animated on the card when it has an interactive version (`.ojs`). Without `picture`, nothing changes. An animated card needs the version of design-tokens that has `.ocots-card-animation`. For ocourses/controle-optimal.dev#6. Tests: `assembler/tests/test_home.py`, `tests/test_filtre.py`.

### Changed

- The example uses design-tokens v0.31.0 instead of v0.30.0.

### Fixed

- **Visible change**: an arrow `->` of a TikZ figure has the same tip on the site as in the PDFs, a full triangle (`render/templates/tikz-figures.tex`). The site had the default tip of TikZ, open and curved. For ocourses/controle-optimal.dev#6. Test: `tests/test_filtre.py`.
- **Visible change**: in the PDF of the slides, a narrow table has the width of its text. It took the whole width as soon as a line of its source was longer than 72 characters. A table without a header has no rule above and below it. The poly and the web slides do not change. For ocourses/controle-optimal.dev#6. Test: `tests/test_filtre.py`.

## v0.28.0 — 2026-12-28

### Changed

- **Visible change**: in the PDF, the address of an activity follows its title in the footnote instead of starting a new line. For ocourses/controle-optimal.dev#5. Test: `tests/test_activites.py`.
- The page of notations in French says "tout le cours" and no longer "tout le polycopié": it is also a page of the site.

### Fixed

- A formula in a line of text is cut after a relation, as LaTeX does, and no longer before any sign, inside a parenthesis or before a "dt"; a long part also after a + or a −, outside the parentheses. On the site (screens under 1400px, where design-tokens lets it be cut) and on the slides. Script: `render/assets/inline-breaks.js`. For ocourses/controle-optimal.dev#5. Test: `tests/test_inline_breaks.py`.
- In a French PDF, a TikZ figure that defines a macro before its `tikzpicture` could stop the build ("ill-formatted floating point number") although it worked on the site: babel makes `;`, `:`, `!` and `?` active there. They are ordinary characters in a figure (`\ocotsfigure`, `render/templates/tikz-figures.tex`), so babel no longer adds a space before them in the text of a figure, as on the site. Test: `tests/test_filtre.py`.

## v0.27.0 — 2026-12-28

### Changed

- **Visible change**: in the PDFs, slides included, a word marked where it is defined (`[word]{.idxdef}`) stands out, in bold and in the colour of the template (`\keyword`). It already did on the site. For ocourses/controle-optimal.dev#5. Test: `tests/test_filtre.py`.
- **Visible change**: in the PDF of the slides, a figure alone on its slide takes 60 % of the height instead of 40 %, and never more than the width. A figure with text around it keeps 40 %. For ocourses/controle-optimal.dev#5. Test: `tests/test_filtre.py`.
- **Visible change**: in the PDF of the slides, there is some space between two paragraphs, and less between the title of a box and its text. For ocourses/controle-optimal.dev#5. Test: `tests/test_filtre.py`.
- The example uses design-tokens v0.30.0 instead of v0.29.1.

### Fixed

- Two interactive figures of a page that import the same name, as `colours`, stopped each other ("defined more than once"): the name is now imported once. Two different things under one name are refused, with a message. Test: `assembler/tests/test_figures.py`.
- "Next", at the foot of the last page of the course, no longer leads to the PDF, nor "Previous", from the notations, to the slides. It needs design-tokens v0.30.0 or later, which hides a second rule in the menu. Test: `tests/test_filtre.py`.
- The note of an activity has no full stop after a title that ends with a question mark. Test: `tests/test_activites.py`.
- A comment before the chapter, in a slides file, made an empty slide on the web, and a block of LaTeX a white page in the PDF. Test: `tests/test_filtre.py`.
- A TikZ figure has the same libraries in the PDFs and on the site (`render/templates/tikz-figures.tex`): with `calc`, it worked in the PDFs only. Test: `tests/test_filtre.py`.
- A table without a caption stopped the PDFs: `No counter 'none' defined`. Test: `tests/test_filtre.py`.
- The page of notations moved every table of the PDF to the right and changed its spacing. Test: `assembler/tests/test_notations.py`.
- A heading with an accent and no label of its own was "not in the PDF" for the check of the numbers. Test: `tests/test_check_numbering.py`.

---

## v0.26.1 — 2026-12-27

### Fixed

- The example uses design-tokens v0.29.1 instead of v0.28.0. A new repository made from it, with Quarto 1.11, hid the titles of the groups of the menu.

---

## v0.26.0 — 2026-12-27

### Added

- A numbered assumption: `::: {#hyp:state}`, cited by `@hyp:state`. It has its own numbers, H1, H2, … through the whole document, in the PDF, on the slides and on the site. For ocourses/demo-course.dev#189.

### Changed

- `actions/setup` installs Quarto 1.11.10 instead of 1.6.36. The engine works with both. With 1.11.10 the practical works run on Julia 1.10 and 1.12. The PDFs have the same text; on the site the formulas are drawn by MathJax 4, in a slightly different font, and each page has a link "Skip to main content", shown by the keyboard only. The titles of the groups of the menu need design-tokens v0.29.1 or later: before it, Quarto 1.11 hides them.

### Fixed

- The first sentence of a page, on the home page, keeps its quotation marks, with every version of Quarto.

---

## v0.25.0 — 2026-12-27

For ocourses/demo-course.dev#188.

### Added

- `docs/porting.md`, the guide to port a LaTeX document: how to create the private repository and the public one, what Pandoc converts, what is rewritten by hand, what goes wrong, and how to add the rest (practical works, exams, translations, Lean, activities).

### Fixed

- With `division = "section"`, a numbered equation has the number of its file in the PDF (2.1), as on the site. The PDF wrote 1, and the comparison of the numbers stopped `./build pdf`.
- With `division = "section"`, the solutions at the end of the PDF have no heading "Chapter 0".

---

## v0.24.0 — 2026-12-27

For ocourses/demo-course.dev#188.

### Added

- The example is a starting point for a new repository: a short chapter (a definition, a theorem and its proof, a figure, an exercise and its solution), the CI, the hook that refuses personal data, `README.md`, `CLAUDE.md`, `publication.toml` and `scripts/publier`. What differs between a course and a research document is in `kinds/course/` and `kinds/document/`, copied over `example/`: the metadata, `structure.toml`, `AGENTS.md`, and a tutorial for a course.
- `bin/test` checks and assembles the example of each kind; `bin/test --host DIR --kind course` (or `document`) makes it.
- `bin/new ../name.dev --kind course` (or `document`) starts a repository from this example: it writes the title and the addresses, adds the submodules, each at a pinned version, turns on the hook, and stops before the first commit. It never writes on GitHub.

### Changed

- A PDF without `institution` in `content/metadata.toml` has no logo; it had that of INP-N7. A repository that relied on it writes `institution = "n7"`.

---

## v0.23.1 — 2026-12-27

For ocourses/demo-course.dev#162.

### Fixed

- `./build site` and `./build review` see a change of the resources of the site (`project: resources` in `render/_quarto.yml`: the activities, the scripts and styles of site-kit), which they left out of date behind "all up to date". One page is rendered, not all of them: Quarto then copies every resource. `./build serve` watches them too.
- A resource removed from the repository is removed from the built site, which kept it, even with `--full`, and would have published it.

---

## v0.23.0 — 2026-12-27

For ocourses/demo-course.dev#187.

### Added

- Three guides that were in the course: `docs/lean.md`, `docs/programming-languages.md` and `docs/resources.md`.

### Changed

- The example has no style sheet of its own: `site-elements.scss`, `slides-elements.scss` and `proof-elements.scss` are in design-tokens v0.28.0. A repository that has these three files moves `render/ocots-style` to v0.28.0, deletes them, and removes them from the themes of `render/_quarto.yml` and `render/_slides.yml`. Sheets of its own (`render/*.scss`) still work as before.

---

## v0.22.0 — 2026-12-27

### Added

- `actions/setup`: what the CI of a repository installs before `./build`. It reads `build.toml` and `content/metadata.toml`: Python and Quarto always, Lean and Julia only when the repository uses them, uv, LaTeX and `pdftocairo` with `practical-works: true`. A repository calls it from its submodule (`uses: ./tools/actions/setup`), so the version of the engine is written once. For ocourses/demo-course.dev#216.
- `bin/test --host DIR` makes the host repository of the tests and runs nothing. For ocourses/demo-course.dev#216.

---

## v0.21.1 — 2026-12-27

### Fixed

- Two builds of the same sources give the same files, byte for byte (PDFs, notebooks, archives and pages), so the public repository only shows what changed. A PDF no longer says when it was compiled, the files of an archive are all dated 1980-01-01, the cells of a notebook are numbered, and the random id of an executed cell is no longer in the page of the site. For ocourses/demo-course.dev#266.
- The lecture notes and the tutorials of a course without `year` in `metadata.toml` no longer show the day of the compilation: they show no date, as the slides already did.

---

## v0.21.0 — 2026-12-27

### Added

- `picture` for a `[[td]]` or a `[[tp]]` of `content/structure.toml`: an image of `content/`, shown on the card of the home page as the first figure of a chapter is. Without it, the card has no picture, as before. For ocourses/demo-course.dev#149.
- Every page of a site with a public repository (`repository` in `content/metadata.toml`) holds what the button "Suggest or report" needs: the version, the issue forms, and the statements, examples, figures and exercises of the page with their Lean links (`script#ocots-discuss`). The button and its window come from design-tokens; with a version that does not have them, nothing changes. `numbering.json` has a new optional object `discuss`. For ocourses/demo-course.dev#213.
- In the issue forms, the field "Where" takes several lines, one per statement chosen. For ocourses/demo-course.dev#213.

### Fixed

- `./build site` renders the home page again when one of its images changes (the illustration, the picture of a card); it kept the old drawing until something else changed. For ocourses/demo-course.dev#149.

---

## v0.20.0 — 2026-12-27

### Changed

- **`publish.py` no longer sends the tree**: `--to` and `--branch` are gone, and [`ocots/publish-tool`](https://github.com/ocots/publish-tool) v1.3.0 does it, with `construit = true`. `--dry-run` is still accepted, and changes nothing. For ocourses/demo-course.dev#186.
- `out/publication/` holds a tree that passed the checks, or does not exist: it is erased first, and a refused tree stays in `out/publication-unverified/`.

### Fixed

- `publish.py` no longer takes a script of the pages for an unpublished solution: it refused the tree of a course that has no unpublished solution. It now reads the tags of the pages, and their comments. For ocourses/demo-course.dev#186.

---

## v0.19.0 — 2026-12-26

### Added

- `./build` says when the clone does not run the pre-commit hook of the repository (`.githooks/pre-commit`), with the command that turns it on. Only with `personal-data = true`, and not in CI. For ocourses/demo-course.dev#186.

### Changed

- **The check of personal data may refuse a file that it accepted before.** For ocourses/demo-course.dev#186.
  - In git, a file that is not text (a PDF, an image, a workbook under another name) is refused, unless `.donnees-personnelles.toml` accepts its path (`autorises`). In the tree to publish, such files are accepted and counted.
  - Every file of text is read, whatever its extension: a list of students passed under the name `list.dat`, or without extension. So are the exports of spreadsheets in UTF-16 and in the encoding of Windows. The scripts of the libraries of Quarto (`site_libs/`) in the tree to publish are still not read: they name their authors.
- The messages of the check are in English.

### Fixed

- The check of personal data refuses when git cannot give a file; it read an empty file, and accepted it. It also sees a link replaced by a file, and a tracked file missing from the working copy, and no longer follows a link out of the repository. For ocourses/demo-course.dev#186.

---

## v0.18.0 — 2026-12-26

### Added

- `kind = "document"` in `content/metadata.toml`, for a work that is not a course (a survey, a working paper): the menu, the home page, the notice of the PDF and the page "How this document is made" no longer speak of a course nor of lecture notes, and the missing academic year is not warned of. Without it, or with `kind = "course"`, nothing changes. For ocourses/demo-course.dev#176.

- The guide [`docs/writing.md`](docs/writing.md) covers every word the engine knows: all the keys of `metadata.toml`, `short` in `structure.toml`, `synonyms`, the notations and the macros. A test refuses a new class, attribute or key of `metadata.toml` that the guide does not have. For ocourses/demo-course.dev#176.

### Changed

- The figures of the site are compiled side by side, as many at a time as the computer has cores, and no longer one by one: the first build of a course with many figures is shorter. For ocourses/demo-course.dev#176.

### Fixed

- Without `content/macros.tex` or `content/references.bib`, `./build` says which file is missing, and that it may be empty. The PDF stopped in LaTeX, on packages to install. For ocourses/demo-course.dev#176.
- With `division = "section"`, the PDF numbers the sections 1, 2, … and no longer 0.1, 0.2, …, which the check of the numbers refused. For ocourses/demo-course.dev#176.
- Without `pdf` in `content/metadata.toml`, the PDF is the one of the view `poly`: the default named a view that does not exist. For ocourses/demo-course.dev#176.

---

## v0.17.0 — 2026-12-26

### Changed

- **A source may be refused that was accepted before**: a mistake that the engine left in the text, or left out, without a word is now an error of `./build`. For ocourses/demo-course.dev#176.
  - A class or an attribute one or two letters away from one of the engine (`::: answr`, `plcae=`, `proof_of=`), with the word to write. The other classes and attributes are accepted as before.
  - A label not written as one (`::: {rem:x}`, `::: rem:x`, a missing brace, an accent).
  - A `$` read as text: a formula not closed, or with a space just inside its signs. A dollar sign is written `\$`.
  - The title of a chapter or of its slides without the label of `structure.toml`.
  - In `structure.toml` and `activities.toml`, an unknown table or key (`solution = "draft"` published the solutions); in `metadata.toml`, a key close to a known one, and a language of `translations` that the engine does not have.
- The messages about a block name its file, by its path in `content/`; a label defined twice says where the first one is. For ocourses/demo-course.dev#176.

### Fixed

- A message instead of a Python traceback: an entry of `structure.toml` without `id` or `file`, `[td]` for `[[td]]`, no `title` in `metadata.toml`, an author without `name`, a logo, an illustration or an institution whose file is missing. For ocourses/demo-course.dev#176.
- The warning about the changelog asks for "## Unreleased" in a work in English, for "## À venir" in French. For ocourses/demo-course.dev#176.

---

## v0.16.3 — 2026-12-26

### Fixed

- **Visible change** (site): on the home page, the card of a tutorial or a practical work whose objectives announce a list ("At the end of this practical work, you can:") gives the items of the list, on the same line. It stopped at the colon.

---

## v0.16.2 — 2026-12-26

### Fixed

- **Visible change** (site): a practical work in several programming languages has the same layout on each of its pages. On the page of the second language, an answer came after the whole exercise instead of after its question, a reference to an object of the page led to the page of the first language, and the review build did not show the draft notice nor the warnings of the page.

---

## v0.16.1 — 2026-12-26

### Changed

- `render/filters/ocots.lua` is split into modules, one per subject, in `render/filters/ocots/` (statements, figures, exercises, slides…), with no change to what it writes. The file keeps its name and its place, and loads them itself: `_quarto.yml` does not change. What the modules share about the document is in `ocots/state.lua`. For ocourses/demo-course.dev#176.

---

## v0.16.0 — 2026-12-26

### Changed

- **Visible change** (PDF): the solutions of a tutorial say so in their title ("TD 1 — Suites réelles — Corrigé"), as those of an exam. In English the word is "Solutions" for both, the one of the link on the site; an exam had "Solution". For ocourses/demo-course.dev#166.
- `build.py` is split into five modules, with no change to the commands nor to what they build: `host.py` (the folders and languages of the host repository, the commands run, the messages), `environments.py` (Python and Julia), `lean_library.py`, `server.py` (`./build serve`), and `build.py` (the command line, the PDFs, the notebooks, the sites). `from build import main` is unchanged; code that takes another name from `build` may have to import it from its new module. For ocourses/demo-course.dev#176.

### Fixed

- PDF: two activities placed after the same paragraph share one footnote. They had one each, whose marks side by side read as one number ("23" for 2 and 3). For ocourses/demo-course.dev#166.
- PDF: the spaces inside « … » do not break, so a guillemet is no longer alone at the end of a line. For ocourses/demo-course.dev#166.
- PDF: the square that ends an example is on the last line of its text, as in a proof; it stood alone on the line below. For ocourses/demo-course.dev#166.

---

## v0.15.0 — 2026-12-26

### Changed

- The link from a chapter to the lecture notes also gives the page in the PDF file, when it is not the printed number: "Lecture notes, p. 1 (7 in the PDF)". The printed numbers start again at 1 after the front matter, and many PDF readers show the other one. LaTeX writes it in the `.aux` file (`render/templates/poly.latex`): run `./build pdf` before `./build site`. With an older `.aux`, the link is as before.

---

## v0.14.0 — 2026-12-26

### Added

- [`docs/writing.md`](docs/writing.md): the guide for the person who writes a document, every block with an example to copy. A test assembles the examples, which are the files of a small course.
- The page of an activity may be translated: `render/activites/<name>.<code>.html` (`atelier-epsilon-n.en.html`) takes the place of `<name>.html` in the site of that language, at the same address. Without that file, the site of a translation serves `<name>.html`, as before.

### Changed

- **A block with an unknown prefix is an error** (`::: {#thn:cauchy}` for `#thm:`), which names the file and lists the prefixes. It was left in the text without number nor message. A document that uses a prefix of its own on purpose has to rename it. For ocourses/demo-course.dev#176.
- The page "How this course is made", the message to the readers and the page on reproduction, in English: six sentences reworded, closer to the French text. For ocourses/demo-course.dev#168.

---

## v0.13.0 — 2026-12-26

### Added

- An answer of an exercise may have a short version, as a proof: child divs `{variant="short"}` and `{variant="full"}`. The site gives both, in tabs, the PDF of a tutorial with its solutions the short one, the PDF of the course the full one. An answer with a single version is shown whole everywhere: nothing changes for a course that has no short version. For rule TD11 of ocourses/conventions.

### Changed

- P2 no longer warns for examples in a row that a text introduces. Without that text (a header or another box comes before them), it still does.
- The warnings P2 and P5 are in English.

---

## v0.12.2 — 2026-12-26

### Fixed

- The slides no longer stop on a JavaScript error when they load ("Cannot read properties of undefined (reading 'Config')"): the math plugin of reveal.js expects MathJax 2, and the page loads MathJax 3. The formulas look the same. For ocourses/demo-course.dev#183.

---

## v0.12.1 — 2026-12-26

### Fixed

- `./build serve` builds again when a file is saved during its first build; the change was ignored until the next save.

---

## v0.12.0 — 2026-12-24

### Changed

- **Visible change** (PDF): a reference with a name is one link, name and number (« Théorème 1.3.1 », « page 9 »), as on the site. Headings are unchanged.
- **Visible change** (PDF): the footnote of an activity gives its address on a line of its own, without `https://`, instead of cutting it in the middle of a sentence.

### Added

- `short` in `content/activities.toml` (optional): the PDF prints `<site>/a/<short>`, a page that the assembler writes in `render/a/` and that sends to the activity. A course adds `render/a/` to its `.gitignore`.

---

## v0.11.0 — 2026-12-24

### Added

- When pages of a site are rendered again, `./build` says why: a source, the style, the engine or a setting changed, with the name of the file when there is only one; `--verbose` lists every file. For ocourses/demo-course.dev#206.

### Fixed

- `./build pdf` no longer makes the next `./build site` render every page: the `.aux` files that it leaves for the assembler were taken for inputs of the pages. Only a chapter whose page number in the PDF changed is rendered. For ocourses/demo-course.dev#206.
- `./build all` assembles the sources once for the PDFs and the notebooks of a language, not twice. For ocourses/demo-course.dev#206.

---

## v0.10.0 — 2026-12-24

### Changed

- When a command run by `./build` fails, the output shown is always limited (25 lines, 60 for the checks of the style and of the numbering), and when that cuts it, all of it is in `out/internal/failed.log`: no need to run the build again to read the rest. The colour codes of Quarto no longer appear outside a terminal. For ocourses/demo-course.dev#203.

---

## v0.9.0 — 2026-12-24

### Changed

- **Visible change**: `./build` says what it builds, in which language, and ends with the time spent and where the results are. Each warning is given once, at the end, the missing translations together; `./build serve` then gives only the new ones. The messages are in the language of the document (`report.py`: French and English; English otherwise); the errors and the help stay in English. For ocourses/demo-course.dev#206.
- Ctrl-C during a build says "Interrupted", with the exit status 130, instead of a Python traceback.
- The internal steps (style, numbering, assemblies, each page) are shown only with `--verbose`, or when one of them fails.

### Added

- The long steps of `./build` are followed live on a terminal: what is being built, how far it is and since when, on one line that is then replaced by the result. It needs the Python package `rich`, which stays optional: without it the output is the same as in a file or a CI, and `./build`, on a terminal, ends with the command that installs it. For ocourses/demo-course.dev#206.
- `./build` warns when submodules are not at the commit that the repository pins, usually after a `git pull`, and gives the command that aligns them. It changes nothing and does not stop.
- `assemble.py --messages <file>`: its warnings and its summary in JSON instead of on the terminal.

---

## v0.8.0 — 2026-12-24

### Fixed

- A faulty source is refused with a message that names the file, instead of being accepted or ending in a Python traceback:
  - a `status` that is missing or misspelt in `content/structure.toml` (a misspelt one left the file out of the public edition without a word), and the misspelt `solutions` of a tutorial;
  - a block `:::` that is never closed, with the line where it opens (it took everything up to the end of the file);
  - a file of `content/structure.toml` that does not exist;
  - a `structure.toml` or `metadata.toml` that is not valid TOML.
- `example/`, which a new repository copies, builds with the current style: it loads `explorer.html`, `activities.html` and `quiz.html`, and is on design-tokens v0.23.0.

---

## v0.7.1 — 2026-12-24

### Fixed

- **Visible change**: from the page "Activities", the link to a language that has no activity leads to the home page of that language; it led to a page that does not exist (`lang.alternates[].missing` in `numbering.json`). The site of a translation no longer has the pages of the activities without a title in its language, whose link back led to a missing card. For ocourses/demo-course.dev#164.
- The decorative images (the pictures of the cards, the illustration of the home page, the logos of the programming languages) have an empty alternative text: a screen reader skips them instead of reading the name of the file. For ocourses/demo-course.dev#164.
- A build no longer stops when Deno, which starts Quarto, crashes at its start ("Segmentation fault", code 139): the engine calls the pandoc of Quarto directly, which is also several times faster, and runs a rendering again after such a crash (`assembler/quarto.py`). For ocourses/demo-course.dev#197.

---

## v0.7.0 — 2026-12-23

### Added

- Exams, `[[exam]]` in `content/structure.toml` (`assembler/exams.py`): a paper and its solutions in PDF (class `ocots-exam`), and a page of the site in the group "Exams" of the menu. An exam writes its own exercises, with their points (`points="8"`, and those of each answer, which must add up); its paper cannot cite the course, its solutions can. Its paper (`status`) and its solutions (`solutions`) are published separately, neither by default, and the publication stops when it finds a trace of an exam that is not published. A host adds `render/exam-*` to its `.gitignore`. For ocourses/demo-course.dev#197.
- `numbering.json`: the files of kind `exam`, with `year`, `session`, `points` and `instructions`.

### Fixed

- **Visible change**: in the PDF of the solutions of a tutorial, a solution starts on the line of its mark; it started on the next one. For ocourses/demo-course.dev#197.

---

## v0.6.0 — 2026-12-23

### Changed

- **Visible change**: a statement that has a block "Explorer" (Lean, models, several proofs) keeps its proof under it, folded, as every other statement; it was an entry of the block only. The proof shown is the first variant that the view of the site gives; the block has them all. The proof and the block are in a `.ocots-with-explorer`, and the block no longer marks an entry to show first (`data-selected`): it starts with the statement. Needs the version of design-tokens that opens the block in a window; with an older one, the block unfolds under the proof. For ocourses/demo-course.dev#196.

---

## v0.5.1 — 2026-12-23

### Fixed

- **Visible change**: an entry of the index that names a statement ("Théorème 1.1.2") leads to that statement, its title included; it led to the line of the word, below the title. An entry of the text, of a proof or of a solution still leads to the word. The search follows. For ocourses/demo-course.dev#165.

---

## v0.5.0 — 2026-12-23

### Changed

- **Visible change**: the page "How this course is made" links to the common page of the conventions in the language of the site (`comment-cest-fait.<language>.md`), when the pinned conventions have it. Otherwise it cites the French page by its own title and says that it is in French. For ocourses/demo-course.dev#143.
- **Visible change**: the group "Resources" of the menu is split in three, by use: "Resources" (the PDF, the slides, the activities), "Reference" (the notations, the bibliography, the index, the formalisation) and "About" (the changelog, how the course is made). The pages, their addresses and their order do not change; a group without a page is not in the menu. For ocourses/demo-course.dev#150.
- **Visible change**: the cards of the home page take the whole width, in the order in which one works: a tutorial or a practical work comes after the last chapter it draws on. Each says what its page is for, in the words of the page (the objectives of a tutorial, or the opening of any other page); a chapter has its first figure, a practical work in several languages a link to each. They need the version of design-tokens that styles them. For ocourses/demo-course.dev#149.

### Added

- `illustration` in `content/metadata.toml`: a file of `content/`, shown in a corner of the home page. For ocourses/demo-course.dev#149.
- A question in a chapter, `::: {.quiz about="def:..."}`: its choices, the right ones ticked (`- [x]`), what explains each of them, and its answer (`assembler/quiz.py`). The site lets the reader answer (add `ocots-style/assets/quiz.html` to `include-after-body`), the poly prints the answers after the solutions, and the slides show it as a quick question. `::: flash` does not change. For ocourses/demo-course.dev#142.

---

## v0.4.1 — 2026-12-23

### Fixed

- **Visible change**: the page "How this course is made" and the title page of the PDF said that every change is read and validated by the author. They now say that the author decides what goes in without reading every change in detail, and refer to the conventions.

---

## v0.4.0 — 2026-12-22

### Added

- The page "Activities" of the site, in the group "Resources" of the menu: a card per activity of `content/activities.toml`, by chapter. A course without this file has no page. For ocourses/demo-course.dev#140.
- An activity in a chapter: `::: {activity="name"}` around the sentence that brings it. The site shows the sentence and the card; a PDF has a footnote with the address of the activity; the slides have this link on the first slide of the statement it is about. For ocourses/demo-course.dev#140.

---

## v0.3.0 — 2026-12-22

### Added

- The publication gives a reader what is needed to redo the work (`reproduce.py`, for ocots/agent-rules#13): the sources of the Lean library (`lean/`), the page `REPRODUCE.md` (one per language), the script `./reproduce`, and a workflow that runs it on every publication, from a fresh clone. What the last full run took is written in `content/metadata.toml`, `[reproduce.lean]` and `[reproduce.code]`; without it, the page says that it was not measured.
- Issue forms in the public repository, in the language of the work: an error, a Lean statement that differs from the text, a result not reproduced, a question or a suggestion.
- **Visible change**: the message to the readers, with a direct link to the issue forms of the public repository, is generated: home page, pages "Formalisation" and "How this course is made", title page of the PDF, README. A repository that wrote it in `about` (`content/metadata.toml`) removes it there.

### Fixed

- **Visible change**: the page "How this course is made" said that the sources of the course are public. It now says what the public repository holds, and that the sources of the text are not in it.

---

## v0.2.0 — 2026-12-22

### Added

- `lean/query.lean`: the status of the declarations of a Lean library, which `./build lean` ran but the engine did not have. It also gives where the statement of a theorem ends, read by Lean's own parser: `numbering.json` has the `statement` and the `proof` of each theorem. For ocourses/demo-course.dev#45 and ocourses/demo-course.dev#46.
- The colours of the Lean code on the site (`render/assets/lean4.xml`), loaded only by a repository whose statements are linked to Lean.
- `./build test` checks that `render/_quarto.yml` and `render/_slides.yml` load the filter and the scripts of the engine, those of design-tokens, and every style sheet of the repository.
- The page "Formalisation" of the site: per chapter, the statements linked to Lean, their declarations and their state. For ocourses/demo-course.dev#45.

- Models and counter-models: an example says of which statement it is a model (`of="thm:x"`) and which hypothesis it drops (`drops="name"`); the statement names its hypotheses (`[text]{.hyp name="name"}`). With `place="collection"`, the example is on the site only, without a number. For ocourses/demo-course.dev#46.
- The block "Explorer" of the site, under a statement with Lean or a model: its statement, its proof, its models and its counter-models, each as a text and in Lean. It needs the assets of design-tokens that have `explorer.html`, loaded in `render/_quarto.yml`; without them everything is there, in sequence.
- The page "Formalisation" has the models, and for each named hypothesis its counter-models. The search has one entry per model.
- The search finds the other forms of a word: "convergente" also finds "converge" and "convergence", in French and in English, with or without accents. For ocourses/demo-course.dev#81.

### Changed

- **Visible change**: under a statement with Lean or a model, the block "Explorer" replaces the drawer "Lean" and the folded proof. The PDF does not change.
- **An example is `exa:…`**, the prefix of the conventions; `ex:…` is an error that says so.
- A translation gives the same Lean declarations, models and hypotheses as its original: a difference is an error.
- `./build test` of a repository no longer runs the tests of the engine and of design-tokens: their own CI runs them for each version. It keeps what depends on the repository.
- A Lean project that does not require Mathlib is accepted: nothing is downloaded for it.

---

## v0.1.0 — 2026-12-22

### Added

- The engine of ocourses/demo-course.dev, imported without any change to its code: assembler, filter, build, templates, default views, and their tests. For ocourses/demo-course.dev#53.
- `bin/test`: runs the tests in a temporary host repository made from `example/`.
- `build.toml`, at the root of a repository: its steps (`lean`, `julia`) and its checks (`personal-data`), all to be stated. They replace the tests on the existence of `lean/` and `code/`. For ocourses/demo-course.dev#53.
- The filter, the templates and the scripts of the pages are read from the engine, installed in `render/engine/` at every assembly; the views of the engine are the defaults, which `views/<name>.toml` of the repository replaces. A repository keeps no copy of them.
