# Lean: the installation and the shared store

This guide is for a repository that has a Lean library in `lean/`. It says what `./build lean` installs, where it puts it, and what the reader sees. How to tie a statement to a declaration is in [`writing.md`](writing.md#models-and-counter-models).

## The toolchain

Lean is installed by [elan](https://github.com/leanprover/elan), its version manager, in `~/.elan`. One installation serves every project: elan downloads the toolchain written in `lean/lean-toolchain`, once for all the projects that ask for the same one. `./build` does not install elan.

## The store: one copy per set of versions

The compiled dependencies of a library that uses Mathlib take about 7 GB, in `lean/.lake/packages`. `./build lean` shares them between all the clones and worktrees that pin the same versions.

- **The key** is computed from the toolchain (`lean/lean-toolchain`) and from the name and revision of each package (`lean/lake-manifest.json`). Two clones have the same key only when they pin the same versions.
- **The store** is `~/.cache/ocots/lean/<key>/packages`, and `lean/.lake/packages` is a symbolic link to it. The environment variable `OCOTS_LEAN_STORE` changes the root, `~/.cache/ocots/lean`.
- **A clone that already has its own copy** gives it to the store when the store has none for this key: nothing is downloaded again. When the store has one, the copy is deleted and replaced by the link.
- **The rest of `lean/.lake`**, the compiled library itself, stays in the clone.

## The download

The first build with a version of Mathlib runs `lake exe cache get`, which downloads Mathlib already compiled: several gigabytes. The next clones with this version find it in the store. A new version of Mathlib has a new key, so it is downloaded once.

`./build prune` deletes what no build has used for 60 days, in this store and in that of the [Python environments](programming-languages.md#the-python-environment). `--days N` changes the limit and `--dry-run` only prints the list. A version deleted by mistake is downloaded again by the next build that needs it.

## What is in git

`lean/lean-toolchain` and `lean/lake-manifest.json`, which pin the versions. The toolchain, the store and the link belong to the machine: `lean/.lake` is ignored by git, and the build makes the link again.

## What the PDF shows

The site always shows that a statement is formalised. For a PDF, its view decides, with the key `lean` of `[view]`:

| `lean` | In the PDF |
|---|---|
| `"none"` (the default) | nothing |
| `"mark"` | a mark "Lean" in the title of the statement |
| `"appendix"` | the mark, and an appendix with the declarations and the `lean-note` blocks |

The view of the engine is `tools/views/poly.toml`; a file `views/poly.toml` of the repository replaces it. The check does not depend on this choice: a link to a missing declaration, a `sorry` or an axiom that is not one of Lean's standard ones stops the build in the three cases.
