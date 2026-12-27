# Porting a LaTeX document

This guide is for the person who has a document in LaTeX (a course, a survey, an article) and wants to continue it here. It says how to start the repositories, what Pandoc converts, what is rewritten by hand, and how to add the rest later. The syntax of the blocks is in [`writing.md`](writing.md); this guide links to it and does not repeat it.

**Port one chapter first**, up to a PDF and a site that you have read. It shows which of your macros and figures need work, before you repeat it for the others.

## The two repositories

A document has a private repository, `name.dev`, which holds the sources, and a public one, `name`, which receives only what is built.

1. **Start the private one**, from a clone of doc-engine at a published version:

   ```bash
   bin/new ../name.dev --kind document      # or --kind course
   ```

   It stops before the first commit. Create the private repository on GitHub, commit and push.
2. **Set what the document is** in `content/metadata.toml`: `division = "section"` for an article, whose files are sections; `"chapter"` for a book. For a text in English, set `language = "en"` and replace or delete `content/notations.toml`, whose example is in French.
3. **Create the public one** when the document is ready to be published: an empty repository on GitHub, cloned beside `name.dev` (`chemin` in `publication.toml` says where), with GitHub Pages set to the source "GitHub Actions". `scripts/publier initialiser` makes its first commit.
4. **Publish** with `scripts/publier simuler` (a report, nothing is written), `preparer` (a local commit), `deployer` (a pull request on the public repository), then `finaliser` once it is merged.

## A first draft with Pandoc

```bash
quarto pandoc -f latex-latex_macros -t markdown --wrap=none theorems.tex chapter.tex -o draft.md
```

`theorems.tex` holds the `\newtheorem` lines of your preamble, and nothing else: without them, Pandoc loses the titles of the statements (`\begin{theorem}[Title]`), without a warning. A `\documentclass` before a chapter that has no `\begin{document}` gives an empty draft.

`-latex_macros` keeps your macros in the formulas instead of expanding them. Their definitions go to `content/macros.tex`, and the bibliography to `content/references.bib`. Then copy the draft into the files of `content/`, listed in `structure.toml`, block by block.

| In LaTeX | After Pandoc | To do |
|---|---|---|
| text, `\emph`, lists, footnotes, simple tables | converted | read it again |
| `\section` with its `\label` | converted | the level: one title of level 1 per file, and a label `chap:` or `sec:` |
| formulas | converted, macros kept | [below](#formulas-and-macros) |
| `\cite{a,b}` | `[@a; @b]` | no colon in a key; a page is written `[@a, p. 3]` |
| `\ref`, `\eqref` | a link with `reference-type` | write `@label`: the engine adds the name and the number, so delete "Theorem" or "Figure" before it |
| `theorem`, `definition`, … | a block with the title in bold and the text in italics | rewrite as a [block](writing.md#blocks): the prefix of the label gives the kind and the number |
| `proof` | a block without its statement | a block with `proof-of="thm:…"` |
| TikZ figures | **lost** | the drawing in `content/figures/<name>.tex`, and a [block `fig:`](writing.md#figures) with the caption |
| `\index{…}` | **lost, without a warning** | `[word]{.idxdef}` or `[word]{.idx}` |
| exercises and solutions | plain blocks | a block `exo:` with its [answers](writing.md#exercises) inside |

For example, this LaTeX:

<!-- before -->
```latex
\begin{definition}[Mean]\label{def:mean}
The \emph{mean}\index{mean} of $x_1, \dots, x_n$ is
\begin{equation}\label{eq:mean}
  \mean{x} = \frac{1}{n} \sum_{i=1}^n x_i.
\end{equation}
\end{definition}

By Definition~\ref{def:mean}, the mean is linear.

\begin{proposition}\label{prop:shift}
If $y_i = x_i + c$, then $\mean{y} = \mean{x} + c$.
\end{proposition}

\begin{proof}
Put $y_i$ in \eqref{eq:mean}.
\end{proof}
```

becomes:

<!-- file: mean/mean.qmd -->
```markdown
# Mean {#chap:mean}

One number may stand for many.

::: {#def:mean}
### Mean
The [mean]{.idxdef} of $x_1, \dots, x_n$ is
$$
\mean{x} = \frac{1}{n} \sum_{i=1}^n x_i.
\label{eq:mean}
$$
:::

By @def:mean, the mean is linear.

::: {#prop:shift}
If $y_i = x_i + c$, then $\mean{y} = \mean{x} + c$.
:::

::: {proof-of="prop:shift"}
Put $y_i$ in @eq:mean.
:::
```

## What goes wrong

### Formulas and macros

- In `content/macros.tex`, write `\providecommand`, not `\newcommand`: a name that the template already has, such as `\R`, stops the PDF.
- In a practical work, use only `\providecommand`, `\newcommand` or `\renewcommand`, without a default argument: the notebooks do not expand `\def` or `\DeclareMathOperator`.
- `align` becomes `aligned` inside `$$ … $$`, with **one `\label` for the whole formula**. Lines that are cited one by one are separate formulas.

### Text

- **LaTeX left in the text (`\emph{…}`, `\index{…}`, `\vspace`) is in the PDF but disappears from the site, without a warning.** Search the ported files for a backslash outside the formulas.
- A block begins after a blank line, and does not contain another block with a label.
- An image such as `![](picture.png)` is in the PDF but is not copied to the site. A figure is a TikZ source.

### Figures

- A colour of its own is refused in a figure, so that it follows the dark theme. Use `ocots-c-series-1` to `ocots-c-series-4` for the curves, `ocots-c-series-ink`, `-muted` and `-grid` for the rest.
- A figure that reads `data/<name>.csv` needs the script that writes it, `code/experiments/<name>.jl`.

## Checking

```bash
./build test       # the labels, the references, the figures
./build pdf        # what ./build test does not see: a formula or a macro that LaTeX refuses
./build site       # then open it: what is missing here and not in the PDF is LaTeX left in the text
```

Compare the PDF with the old one: the statements, the equations, the citations. The numbers may differ; the references follow them.

## Adding the rest

The starting point has neither practical works, exams, slides, translations, Lean nor activities. Each is added when the document needs it:

| To add | What to write | Guide |
|---|---|---|
| tutorials, practical works, exams | the file, and its `[[td]]`, `[[tp]]` or `[[exam]]` in `structure.toml` | [writing](writing.md#tutorials-practical-works-and-exams), [languages and environments](programming-languages.md) |
| slides | `<chapter>.slides.qmd`, and `slides` in `structure.toml` | [writing](writing.md#slides) |
| another language | `translations` in `metadata.toml`, then the translated files | [writing](writing.md#translations) |
| activities | `content/activities.toml` and the pages in `render/activites/` | [writing](writing.md#questions-and-activities) |
| Lean proofs | a library in `lean/`, and `lean = true` in `build.toml` | [writing](writing.md#models-and-counter-models), [Lean](lean.md) |
| computations in Julia | `code/`, `julia = true` in `build.toml`, and the version in `metadata.toml` | [README](../README.md#buildtoml) |
| the logo of an institution | `institution` in `metadata.toml` | [writing](writing.md#the-files) |
