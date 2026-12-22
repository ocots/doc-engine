# Changelog

One section per version, the most recent first. The section "Unreleased" collects the changes of the pull requests; it becomes `## vX.Y.Z — YYYY-MM-DD` in the pull request that releases the version, and merging that pull request tags it.

---

## Unreleased

### Added

- `lean/query.lean`: the status of the declarations of a Lean library, which `./build lean` ran but the engine did not have. It also gives where the statement of a theorem ends, read by Lean's own parser: `numbering.json` has the `statement` and the `proof` of each theorem. For ocourses/demo-course.dev#45 and ocourses/demo-course.dev#46.
- The colours of the Lean code on the site (`render/assets/lean4.xml`), loaded only by a repository whose statements are linked to Lean.
- `./build test` checks that `render/_quarto.yml` and `render/_slides.yml` load the filter and the scripts of the engine, and every style sheet of the repository.
- The page "Formalisation" of the site: per chapter, the statements linked to Lean, their declarations and their state. For ocourses/demo-course.dev#45.

### Changed

- `./build test` of a repository no longer runs the tests of the engine and of design-tokens: their own CI runs them for each version. It keeps what depends on the repository.
- A Lean project that does not require Mathlib is accepted: nothing is downloaded for it.

---

## v0.1.0 — 2026-12-22

### Added

- The engine of ocourses/demo-course.dev, imported without any change to its code: assembler, filter, build, templates, default views, and their tests. For ocourses/demo-course.dev#53.
- `bin/test`: runs the tests in a temporary host repository made from `example/`.
- `build.toml`, at the root of a repository: its steps (`lean`, `julia`) and its checks (`personal-data`), all to be stated. They replace the tests on the existence of `lean/` and `code/`. For ocourses/demo-course.dev#53.
- The filter, the templates and the scripts of the pages are read from the engine, installed in `render/engine/` at every assembly; the views of the engine are the defaults, which `views/<name>.toml` of the repository replaces. A repository keeps no copy of them.
