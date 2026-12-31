# Table of contents, notations, bibliography and index

The PDF and the site give the same four resources, from the same sources. On the site each one has its page, in the group "Reference" of the menu, the table of contents at its head, or "Resources" for the activities; an empty one has no page. How to write them is in [`writing.md`](writing.md): [the citations and the index](writing.md#a-chapter), [the notations](writing.md#notations-and-macros). This guide says what the reader gets.

| Resource | Source | In the PDF | Page of the site |
|---|---|---|---|
| Table of contents | the headers of the parts and chapters | at the start | `sommaire.html` |
| Notations | `content/notations.toml` | after the table of contents | `notations.html` |
| Bibliography | `content/references.bib` | before the index | `bibliographie.html` |
| Index | the marks `.idxdef` and `.idx` of the chapters | at the end | `index-notions.html` |

## The table of contents

- **On the site**, it lists the parts, the chapters and their sections, with the numbers of the PDF. The headers `###` are folded under their section, without a number, as in the chapters.
- **The supplement, the tutorials and the practical works** are not in it: they are documents of their own.
- **It is not in the search**: its titles are found in the pages that have them.

## The bibliography

- **A reference has one number** in the whole document, on the site and in the PDF. The assembler computes it once, with citeproc, over all the references cited, sorted by author (`assembler/assembler/numeric.csl`).
- **A key that is not in `references.bib`** stops the build. A reference that is never cited is not in the bibliography.
- **An entry on the site** has three lines: the title, the authors, then where it was published. With a DOI (`doi = {10.1137/0301006}`, without `https://doi.org/`) or, failing that, a `url`, the title leads there, and the DOI is a link at the end. The PDF has the same entry on one line, authors first, with the same link at the end.
- **The volume of a book** comes with its series: without `series`, the reader sees only "vol. 87". A series with the word "and" has double braces, `series = {{Advances in Design and Control}}`: BibTeX reads "and" as the separator of a list, and the word was translated.
- **Several references, or a place in one**: `[@abbott2015; @rudin1976]`, `[@abbott2015, chap. 2]`.
- **The PDF of a tutorial** has no bibliography: it writes "[1] of the lecture notes".
- **A title in English** has double braces, `title = {{Understanding Analysis}}`. Without them, the English version of the document changes its capital letters.

## The index

- **On the site**, an entry says where each mark is ("Definition 1.1.1") and leads there. The definitions come first, in bold.
- **A mark that the site does not show** is not in the index: one in a solution that is not published, or in the other variant of a proof.
- **The anchor of a mark in the text**, such as `idx-7`, is its rank in the chapter. It changes when a mark is added before it, so do not link to it from elsewhere. A mark in a statement leads to the label of the statement, which does not change.
- **An accent in an entry** needs a sort key: `entry="Suite bornee@Suite bornée"`.
- **The build warns** about what is probably a mistake: an entry used and never defined (unless it is in the statement of a result: "Conservation of energy" has no definition), an entry defined at several places, two entries that differ only by case, accents, a plural or a sort key, and a chapter without any mark in a document that has an index. The supplement may define a word again, since its PDF has an index of its own. When a word names two notions, a subentry says which one: `entry="Solution!of a linear system"`. Two definitions in the same block or in the same section are not told apart.
