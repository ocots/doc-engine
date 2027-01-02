# A practical work in several programming languages

A practical work is written once, with its code in Julia, in Python, or in both. This guide says what the engine makes of it and which environment runs it. How to write the text is in [`writing.md`](writing.md#tutorials-practical-works-and-exams).

Here a *language* is a programming language. The language of the text is `language` and `translations`, in `content/metadata.toml`.

## Declaring the languages

`programming-languages`, in the `[[tp]]` of `content/structure.toml`, lists them. The first one is the default of the site. Without this key, it is `["julia"]`.

The assembler refuses, with the file and the line:

- a language that it does not know, or declared twice;
- a `.code` group without exactly one cell for each declared language;
- with several languages, a cell that runs outside a `.code` group: it would exist in one language only.

## What is made

Quarto runs one engine per document. The assembler therefore writes one document per language in `render/proglang/`, from the single source, and one page for each. For the first practical work:

| | Julia | Python |
|---|---|---|
| page | `tp-1-julia.html` | `tp-1-python.html` |
| engine of the page | `julia`, with the project of the folder of the practical work | `jupyter` |
| notebooks | `tp-1-julia.ipynb`, `tp-1-julia-corrige.ipynb` | `tp-1-python.ipynb`, `tp-1-python-corrige.ipynb` |
| files of the archive, beside the notebook | `Project.toml`, `Manifest.toml` | `pyproject.toml`, `uv.lock`, a generated `requirements.txt` |
| Binder | `binder/Project.toml`: the packages of all the practical works in Julia, and IJulia | `binder/requirements.txt`: those of all the practical works in Python; `binder/runtime.txt`: the highest version of Python that their `requires-python` ask for |

An archive has only the environment and the scripts of its own language. The page offers the archive, not the notebook alone, which misses the files beside it. Colab opens the notebook alone: its first cell, added by `colab.py`, downloads those files.

On the site, the menu and the home page lead to the default language. Beside the title, the logos of the languages lead from one page to the other. The browser remembers the choice: the links of the menu and of the cards then lead to that language, when the practical work has it. A page is never redirected, so a link to a page opens that page.

The logos have their own licenses, in [`render/assets/langs/LICENSE.md`](../render/assets/langs/LICENSE.md). That of Julia is CC BY-NC-SA, which does not allow a commercial use.

## The Python environment

`./build` installs nothing in the Python of the machine. It makes a virtual environment for each set of packages, and Quarto runs the practical work with it.

- **The packages.** The folder of the practical work has a `pyproject.toml`: what the notebook imports in `dependencies`, and `jupyter` and `ipykernel`, which run it, in the group `dev`. Its `uv.lock` gives the exact version of every package, as `Manifest.toml` does for Julia.
- **The lock.** `./build lock` writes it, after each change of `pyproject.toml`; `./build lock --upgrade` moves to the latest versions allowed. A build never changes it: when it does not match `pyproject.toml`, the build stops.
- **The tool.** A locked practical work needs [`uv`](https://docs.astral.sh/uv/), because `pip` would not install the versions of the lock. A practical work with only a `requirements.txt` still works, with `uv` if it is there, otherwise with `venv` and `pip`; the engine adds `jupyter` and `ipykernel`. Having both `pyproject.toml` and `requirements.txt` is an error.
- **The students** receive the `requirements.txt` generated from the lock, without Jupyter, for those who do not have `uv`, and for Binder. Binder has a single environment: two practical works that lock two versions of the same package stop the publication.
- **The Python it starts from** is `OCOTS_PYTHON` if it is set, then `QUARTO_PYTHON`, then the one that runs `./build`.
- **The kernel** is the one of this environment, even when a kernel `python3` is installed for the user: the build sets `JUPYTER_PREFER_ENV_PATH`.
- **The store** is `~/.cache/ocots/python/<key>`; `OCOTS_PYTHON_STORE` changes the root. The key is computed from the version of Python and the lock, so the clones and worktrees with the same versions share an environment. An installation that was interrupted is made again by the next build.

`./build prune` deletes the environments that no build has used for 60 days, as it does for [Lean](lean.md#the-download).

## In the CI

`./build tp --drafts` and `./build review --full` run every language: a cell that fails in one of them fails the build.
