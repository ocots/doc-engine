# Writing a document

This guide is for the person who writes the text in `content/`: every block the engine knows, with an example to copy. The examples are the files of one small course, in the order of the guide; the line above each one names its file. The test [`tests/test_writing.py`](../tests/test_writing.py) assembles them, so that they stay right.

The text is [Pandoc Markdown](https://pandoc.org/MANUAL.html#pandocs-markdown), as Quarto reads it. The engine adds blocks that have a label: it numbers them, checks the references, and decides what the site, the PDF and the slides show. When something is wrong, `./build` stops and names the file. A misspelt class, attribute or key is refused, with the word to write.

| I want to write | Section |
|---|---|
| a chapter, its sections, a reference | [A chapter](#a-chapter) |
| a definition, a theorem, a remark, a figure, a proof | [Blocks](#blocks) |
| an exercise and its solution | [Exercises](#exercises) |
| a question with choices, an activity | [Questions and activities](#questions-and-activities) |
| an example that shows what a hypothesis is for | [Models and counter-models](#models-and-counter-models) |
| the slides of a chapter | [Slides](#slides) |
| a tutorial, a practical work, an exam | [Tutorials, practical works and exams](#tutorials-practical-works-and-exams) |
| the same text in another language | [Translations](#translations) |
| the list of notations, a macro for the formulas | [Notations and macros](#notations-and-macros) |

## The files

`content/metadata.toml` says what the document is.

<!-- file: metadata.toml -->
```toml
title = "Sequences"
subtitle = "a small course"
short-title = "Sequences"
language = "en"
translations = ["fr"]
division = "chapter"      # a file is a chapter; "section" for a document without chapters
pdf = "poly"
year = "2026-2027"

[fr]
title = "Suites"
subtitle = "un petit cours"
short-title = "Suites"

[[author]]
name = "Author"
```

A work that is not a course, such as a survey or a working paper, has `kind = "document"`: the site and the PDF then say "Start reading" and "How this document is made" instead of "Start the course" and "How this course is made". The rest is the same. Without tutorials, practical works or exams in `structure.toml`, the site shows no trace of them.

The other keys are optional:

| Key | What it is |
|---|---|
| `venue` | where the course is given (`"ENSEEIHT, Département Sciences du Numérique"`): above the title on the cover of the PDF and on the home page of the site |
| `abstract` | the summary, under the title of the home page |
| `about` | a short text of your own on the page "How this course is made" |
| `logo` | a file of `content/`, at the top of the menu; without it, the initials of `short-title` |
| `illustration` | a file of `content/`, in the corner of the home page: a decoration, hidden on a phone |
| `model` | the look of the site: `"poly"` (that of the PDF, the default), `"docs"` or `"sobre"`; the reader may choose another one |
| `institution` | the logos of the PDF and of the slides: keys of `template/institutions.json`, separated by commas; without it, no logo |
| `repository` | the public repository, `"owner/name"`: where to report an error, and where the notebooks are opened from; every page then has the button "Suggest or report", which opens an issue with the version, the statements chosen and their links |
| `site` | the address of the published site, for the links printed in the PDF |
| `julia` | the version of Julia that runs the practical works |
| `conventions` | the version of the conventions the work follows, `"X.Y.Z"` |
| `[license]` | `name` and `url` of the license of the text; `LICENSE.md` links to the same address |
| `[reproduce.lean]`, `[reproduce.code]` | what the last full reproduction took, as measured: `date`, `machine`, `time`, `download`, `disk` |

The table of a translation (`[fr]` above) may give any of the texts again: `title`, `subtitle`, `venue`, `short-title`, `abstract`, `about`.

`content/structure.toml` lists the files, in the order of the document. A file that is not in it is not in the document.

<!-- file: structure.toml -->
```toml
[[section]]
id = "chap:sequences"                        # the label of the title of the file
file = "sequences/sequences.qmd"
slides = "sequences/sequences.slides.qmd"    # optional
status = "published"                         # or "draft": in the teachers' edition only
solutions = "published"                      # the default; "draft": for the teachers only

[[td]]
id = "td:1"
file = "td/td1.qmd"
status = "published"
solutions = "draft"                          # the default for a tutorial

[[tp]]
id = "tp:1"
file = "tp/tp1.qmd"
status = "published"
programming-languages = ["julia", "python"]

[[exam]]
id = "exam:2026-2027-s1"
year = "2026-2027"
session = "1"
file = "exams/s1.qmd"
status = "draft"                             # "published" once the exam is over
solutions = "draft"
```

A chapter, a tutorial or a practical work may have `picture = "..."`, shown on its card of the home page:

- `picture = "fig:inverse"`: a figure of `content/figures/`, by its label. The text does not have to include it. When it has an interactive version (`inverse.ojs`), the card shows that one, for instance an animation, and the drawing `inverse.tex` without JavaScript. A card is small: draw a figure for it, with one panel and no table.
- `picture = "figures/heron.svg"`: an image of `content/` (SVG, PNG, JPEG or WebP).

It is a decoration: a screen reader skips the image, and the dark theme changes its colours as those of the figures. Without `picture`, the card of a chapter shows its first figure, fixed, and the others show none.

A file may also have `short = "..."`, a shorter title for the menu of the site. A tutorial or a practical work (`[[td]]`, `[[tp]]`) has the same key: its item in the menu is `TD 1 - <short title>`, or `TD 1 - <title>` without it. The chapters may be grouped in parts: `[[part]]`, with its own file, then its `[[part.section]]`. A chapter that belongs to no part, such as an introduction, stays a `[[section]]` and comes before the parts, wherever it is in the file. The chapters are numbered through the whole document. On the home page, the cards of the chapters of a part are under its title, with the first sentence of its file; the page of the part has its text, then the same cards. In the PDF, the text of a part is under its title, on the same page: keep it short, the build warns when it is longer than the page.

```
[[section]]
id = "chap:introduction"
file = "introduction.qmd"
status = "published"

[[part]]
id = "part:limits"
file = "limits.qmd"
status = "published"

[[part.section]]
id = "chap:sequences"
file = "sequences/sequences.qmd"
status = "published"
```

A course may have a supplement, a second PDF for what the course only admits or recalls: a long proof, a reminder. Its chapters are `[[supplement]]` entries, with the same `id`, `file`, `status` and `solutions` as a chapter, by custom in `content/complements/`. They are written as the others and numbered on their own, A, B, C.

- `./build pdf` writes `complements.pdf`, and `./build open complements` opens it. The home page has a button for it, and the menu an item.
- Its bibliography lists what it cites, with the numbers of the course.
- The supplement has no page on the site, no slides and no activity. The search of the site leaves it out.
- `@lem:open` in the course gives "Lemma A.1.2 of the Supplement" and leads to that place in the PDF. A reference from the supplement to the course says where it is too. From one PDF to the other, the link goes through the site (`site` in `metadata.toml`); without a site, there is no link.

```
[[supplement]]
id = "chap:tools"
file = "complements/tools.qmd"
status = "published"
```

A course may have pages of its own on the site, outside the chapters: how to install what the practical works need, for instance. Each one is a `[[page]]`, and an item of the group "Resources" of the menu.

```
[[page]]
file = "help/getting-started.qmd"            # the page is getting-started.html
status = "published"
short = "Getting started"                    # optional, for the menu
```

- The file starts with its title, `# Title`. The rest is text, with the macros and the references `@chap:...` of the course. Its statements would have no number: it has no exercise and no theorem.
- It is on the site only, in no PDF. A notebook leads to it by its full address.
- Two pages may not have the same name: the build refuses the name of a page that the site already has.

`content/journal.md` tells the students what changed; it is a page of the site. What is new goes under `## Unreleased`, which becomes `## X.Y.Z` when that version is published.

<!-- file: journal.md -->
```markdown
# Changelog

## Unreleased

- First version of the course.
```

## A chapter

One file, one title of level 1, with the label given in `structure.toml`. The titles of level 2 are its sections.

<!-- file: sequences/sequences.qmd -->
```markdown
# Sequences {#chap:sequences}

A sequence may come as close as one likes to a number without ever reaching it.

## Convergence {#sec:convergence}

A [sequence]{.idxdef entry="Sequence"} is written $(u_n)$. This section says what it means for it to *converge*; the main result is the @thm:monotone, and the notation follows [@bourbaki].

$$
u_n = \frac{1}{n+1}
\label{eq:inverse}
$$

The terms of @eq:inverse decrease.
```

- **A short title for the outline**: a section may have `short="..."`, as in `## Gradient by the direct method {#sec:direct short="Direct method"}`. The outline "Sur cette page" at the right of the site shows it, after the number of the section; the page, the PDF and the slides keep the full title, which is also the tooltip of the link in the outline. A title of level 3 may have one too.
- **A reference** is `@` and the label: `@thm:monotone`, `@eq:inverse`, `@sec:convergence`. The engine writes the name and the number. A title of level 3 may have a label too, `### The price {#sec:price}`: a reference gives its number in the PDFs, and its title on the site, which does not number it. A reference to a label that does not exist is an error.
- **A formula** is between two `$`, with no space just inside them. A dollar sign in the text is written `\$`.
- **An equation** has a number only when it has a `\label{eq:...}`.
- **A citation** is `[@key]`, with the key of an entry of `content/references.bib`. A key has no colon. Give the entry its `doi`, or a `url`: its title then leads there on the site.
- **The index**: `[text]{.idxdef}` where a word is defined, `[text]{.idx}` where it is used. `entry="..."` gives the entry when it is not the text itself, with `!` before a subentry (`entry="Sequence!bounded"`) and `@` after a sort key. `synonyms="limit point, cluster point"` gives other words, separated by commas, that the search of the site also finds.

<!-- file: references.bib -->
```bibtex
@book{bourbaki,
  author = {Bourbaki, Nicolas},
  title = {General Topology},
  publisher = {Springer},
  year = {1995}
}
```

## Blocks

A block starts with `:::` and its label in braces, and ends with `:::`. **There is a blank line before it.** The prefix of the label says what the block is:

| Prefix | Block | Number |
|---|---|---|
| `def:` | definition | shared by the five statements |
| `thm:` | theorem | shared by the five statements |
| `prop:` | proposition | shared by the five statements |
| `cor:` | corollary | shared by the five statements |
| `lem:` | lemma | shared by the five statements |
| `hyp:` | assumption | its own: H1, H2, … through the whole document |
| `rem:` | remark | its own |
| `exa:` | example | its own |
| `fig:` | figure | its own |
| `exo:` | exercise | its own |
| `p:` | a paragraph that a view can leave out | none |

After the prefix, a name of letters without accents, digits, `-` and `_`. A label is used once in the whole document. A block with another prefix is an error. A title is optional: a header on the first line of the block.

<!-- file: sequences/sequences.qmd -->
```markdown
::: {#def:convergence}
### Convergence
The sequence $(u_n)$ converges to $\ell$ if, for every $\varepsilon > 0$, there is an integer $N$ such that $|u_n - \ell| \le \varepsilon$ for every $n \ge N$.
:::

The number $\ell$ is unique.

::: {#rem:first-terms}
The first terms do not matter: only what happens after $N$ does.
:::
```

An assumption is what several statements suppose: write it once, and cite it in each of them ("Under @hyp:state, …"). It has no proof, no Lean statement and no models.

A block does not contain another block that has a label. Two of them do not follow each other without a sentence between them: the build warns (rule P2 of the conventions).

### Proofs and variants

A proof is a block of its own, tied to its statement by `proof-of`. A block may have two versions, `short` and `full`: the PDF, the site and the slides choose among them. A block with variants contains nothing else, and no labelled equation.

<!-- file: sequences/sequences.qmd -->
```markdown
The definition gives a first property.

::: {#prop:bounded}
Every sequence that converges is bounded.
:::

::: {proof-of="prop:bounded"}
:::: {variant="short"}
Apply the @def:convergence with $\varepsilon = 1$.
::::

:::: {variant="full"}
Apply the @def:convergence with $\varepsilon = 1$: there is an $N$ such that $|u_n| \le |\ell| + 1$ for every $n \ge N$. The finitely many terms before $N$ are bounded too.
::::
:::
```

A block inside another one needs a different number of colons, here `::::`, only to be easy to read: what matters is that each one is closed.

### Figures

A figure has only its caption. Its drawing is found from its label: `fig:inverse` is `content/figures/inverse.tex`, a TikZ source. An interactive version for the site is `content/figures/inverse.ojs`; two figures of a page may import the same names. A drawing that reads `data/<name>.csv` needs the script `code/experiments/<name>.jl` that writes it.

<!-- file: sequences/sequences.qmd -->
```markdown
The @fig:inverse shows the first terms of @eq:inverse.

::: {#fig:inverse}
The first terms of $u_n = 1/(n+1)$.
:::
```

<!-- file: figures/inverse.tex -->
```latex
\begin{tikzpicture}
  \draw[->] (0,0) -- (4.5,0);
  \foreach \n in {0,...,4} \fill (\n,{2/(\n+1)}) circle (1.5pt);
\end{tikzpicture}
```

### For one format only

A sentence that is true of the PDF only ("the solutions are at the end"), or of the site only, goes in a block of Quarto: `::: {.content-visible when-format="pdf"}`, or `when-format="html"`. Keep it rare: a text that is true everywhere is written once.

## Exercises

An exercise holds its solution: an `::: answer` after each question it answers, **in the item of the list** (indented as its text), or at the end of an exercise without questions. The engine puts the answers where each document needs them, or leaves them out when `solutions = "draft"`.

<!-- file: sequences/sequences.qmd -->
```markdown
Now a sequence to study.

::: {#exo:inverse}
Let $u_n = 1/(n+1)$.

1. Show that $(u_n)$ is decreasing.

   :::: answer
   $n + 2 > n + 1 > 0$, so $u_{n+1} < u_n$.
   ::::

2. Show that $(u_n)$ converges to $0$.

   :::: answer
   ::::: {variant="short"}
   Take $N \ge 1/\varepsilon$.
   :::::

   ::::: {variant="full"}
   Let $\varepsilon > 0$ and $N \ge 1/\varepsilon$. For every $n \ge N$, $0 < u_n \le 1/(N+1) \le \varepsilon$: this is the @def:convergence with $\ell = 0$.
   :::::
   ::::
:::
```

An answer may have a short version, as above: then it has both, `short` and `full`. The exercise itself has no variants.

## Questions and activities

A question has a text, a list of choices with the right ones ticked, and one answer. It has no number and nothing refers to it. The paragraph under a choice, indented, explains it; it is optional. `about` is what to read again.

<!-- file: sequences/sequences.qmd -->
```markdown
::: {.quiz about="prop:bounded"}
Does a bounded sequence always converge?

- [ ] Yes

    The property goes the other way.

- [x] No

:::: answer
No: $((-1)^n)$ is bounded and does not converge.
::::
:::
```

An activity is a page written by hand, `render/activites/<name>.html`, with its thumbnail `<name>.svg`. `content/activities.toml` declares it, and the chapter places it, where it helps the reader, with the sentence that brings it: the site shows its card there, and also on the page "Activities". The build warns of an activity that no chapter places.

<!-- file: activities.toml -->
```toml
[[activity]]
name = "band"
about = "def:convergence"     # the statement it is about
type = "manipulate"           # or "play", "quiz"
minutes = 5
title.en = "The band"         # a language without a title does not show the activity
summary.en = "Tighten the band around the limit."
short = "band"                # optional: the short address printed in the PDF
```

<!-- file: sequences/sequences.qmd -->
```markdown
::: {activity="band"}
The band shows which $N$ goes with which $\varepsilon$.
:::
```

## Models and counter-models

A statement names the hypotheses that a counter-model may drop; an example says what it is for the statement.

<!-- file: sequences/sequences.qmd -->
```markdown
## Monotone sequences {#sec:monotone}

Two hypotheses are enough to converge, without knowing the limit.

::: {#thm:monotone}
### Monotone convergence
Every [increasing]{.hyp name="increasing"} and [bounded]{.hyp name="bounded"} sequence of real numbers converges.
:::

The limit is the least upper bound of the terms.

::: {#exa:geometric of="thm:monotone"}
The sequence $1 - 2^{-n}$ is increasing and bounded: it converges, to $1$.
:::

::: {#exa:integers of="thm:monotone" drops="bounded" place="collection"}
### The integers
The sequence $u_n = n$ is increasing, but it is not bounded: it diverges.
:::
```

- `of` alone is a model; with `drops`, a counter-model, without that hypothesis. Both are in the file of the statement.
- `place="prose"` (default): an ordinary example of the text, also in "Explorer", under its statement. `place="collection"`: in "Explorer" and on the page "Formalisation" only, without a number.

**Lean.** A statement, or a model, may name the Lean declarations that formalise it: `::: {#thm:monotone lean="Sequences.monotone"}`, several of them separated by spaces. For a model, the declaration must be a named theorem, not an `example`. The build checks that each one exists and is proved; whether it says the same thing as the text is for the review. When it does not cover everything, a child block `:::: {variant="lean-note"}` says so.

## Slides

Without a file of its own, a chapter has slides made from its blocks. With one (`slides = "..."` in `structure.toml`), the slides have their own text, and **include** the blocks of the chapter, which keep their numbers. A title of level 2 is a section, a title of level 3 is a slide, and `. . .` is a pause.

<!-- file: sequences/sequences.slides.qmd -->
```markdown
# Sequences {#chap:sequences}

::: opening
As close as one likes to a number, without ever reaching it: $1/(n+1) \to 0$.
:::

## What converging means

### After some rank, every term is in the band

::: {include="def:convergence"}
:::

. . .

::: idea
Choose the band first, the rank after.
:::

### A sequence that converges is bounded

::: {include="prop:bounded" proof="short"}
:::

### True or false?

::: flash
A bounded sequence converges.

:::: answer
False: $((-1)^n)$.
::::
:::

### Your turn

::: invite
Find a rank $N$ for $u_n = 1/(n+1)$ and $\varepsilon = 0.1$.

:::: answer
$N = 9$.
::::
:::

### Increasing and bounded is enough {.bonus}

::: {simplifies="thm:monotone"}
An increasing sequence of numbers in $[0, 1]$ converges.
:::

### What you should be able to do

::: skills
- Show that a sequence converges (@exo:inverse).
:::
```

A figure has a size that suits most slides. `height` changes it for one of them: `::: {include="fig:inverse" height="45%"}` gives the drawing 45 % of the height of the slide, on the web and in the PDF, from 10 % to 90 %. It is never wider than the text. An interactive figure keeps its own size on the web: `height` is then for the PDF only.

| Block | What it is |
|---|---|
| `::: opening` | what the chapter brings, before its first section |
| `::: {include="..."}` | a block of the chapter; for a statement, `proof=` adds a variant of its proof, or `poly` for a link to it; for a figure, `height="45%"` sets its height |
| `::: {simplifies="..."}` | a simpler statement, said to be a special case of the one of the course |
| `::: idea` | the idea of a proof |
| `::: flash` | a quick question; its answer comes after a pause |
| `::: quiz` | the same, with choices written as in a chapter |
| `::: invite` | a time to work; its answer comes after a pause |
| `::: skills` | the closing slide, each item with its exercises |
| `{.bonus}` | on a title: a slide beyond what is expected |

## Tutorials, practical works and exams

**A tutorial** writes no exercise: it includes those of the chapters, with their solutions, and numbers them 1, 2, … It may have objectives and a "going further".

<!-- file: td/td1.qmd -->
```markdown
# Convergence {#td:1}

::: {.objectives}
Use the @def:convergence on a first sequence.
:::

## A first sequence {#sec:td1-first}

::: {exercise="exo:inverse"}
:::

::: {.further}
The @thm:monotone does without the limit.
:::
```

**A practical work** writes its exercises. With several programming languages, each piece of code is in a `.code` block, one cell per language, and a word of code in the text is a `.code` span, on one line. Every language of `structure.toml` is in each of them.

<!-- file: tp/tp1.qmd -->
````markdown
# Computing terms {#tp:1}

The value [`missing`{.julia} `None`{.python}]{.code} marks what you have to write.

::: {#exo:tp1-terms}
Write the function that computes $u_n = 1/(n+1)$.

::::: {.code}
```{julia}
u(n) = missing
```
```{python}
def u(n): return None
```
:::::

:::: answer
::::: {.code}
```{julia}
u(n) = 1 / (n + 1)
```
```{python}
def u(n): return 1 / (n + 1)
```
:::::
::::
:::
````

**An exam** writes its exercises too. Its instructions come first; the three attributes are required, the text is optional. The points of an exercise are a whole number, and those of its answers add up to it. The paper cites only itself; its solutions may cite the course.

<!-- file: exams/s1.qmd -->
```markdown
# Sequences {#exam:2026-2027-s1}

::: {.instructions duration="1 h 30" documents="none" calculator="not allowed"}
The exercises are independent.
:::

::: {#exo:exam-square points="3"}
Let $v_n = 1/(n+1)^2$.

1. Show that $(v_n)$ is bounded.

   :::: {.answer points="1"}
   $0 < v_n \le 1$.
   ::::

2. Show that $(v_n)$ converges to $0$.

   :::: {.answer points="2"}
   $0 < v_n \le 1/(n+1)$; conclude as in the @exo:inverse.
   ::::
:::
```

## Translations

The translation of `td1.qmd` in French is `td1.fr.qmd`, next to it. It has the same titles, blocks, variants, labelled equations and inclusions, with the same labels, in the same order: the numbers are then the same in every language. A file without its translation is given in the original language, with a note.

<!-- file: td/td1.fr.qmd -->
```markdown
# Convergence {#td:1}

::: {.objectives}
Utiliser la @def:convergence sur une première suite.
:::

## Une première suite {#sec:td1-first}

::: {exercise="exo:inverse"}
:::

::: {.further}
Le @thm:monotone se passe de la limite.
:::
```

## Notations and macros

`content/notations.toml` is the list of notations: a page of the site and a page of the PDF. It is optional. The entries keep their order; each has its group and its description in every language of the document. A backslash is doubled, since the file is in TOML.

<!-- file: notations.toml -->
```toml
[[notation]]
symbol = "(u_n)"
group.en = "Sequences"
group.fr = "Suites"
description.en = "sequence with terms $u_n$"
description.fr = "suite de termes $u_n$"

[[notation]]
symbol = "\\abs{x}"
group.en = "Numbers"
group.fr = "Nombres"
description.en = "absolute value of $x$"
description.fr = "valeur absolue de $x$"
```

`content/macros.tex` holds the macros of the formulas, for the PDF and for the site. The file is required, as `content/references.bib` is; both may be empty.

<!-- file: macros.tex -->
```latex
\providecommand{\abs}[1]{\left|#1\right|}
```
