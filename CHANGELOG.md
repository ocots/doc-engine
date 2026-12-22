# Changelog

One section per version, the most recent first. The section "Unreleased" collects the changes of the pull requests; it becomes `## vX.Y.Z — YYYY-MM-DD` in the pull request that releases the version, and merging that pull request tags it.

---

## v0.1.0 — 2026-12-22

### Added

- The engine of ocourses/demo-course.dev, imported without any change to its code: assembler, filter, build, templates, default views, and their tests. For ocourses/demo-course.dev#53.
- `bin/test`: runs the tests in a temporary host repository made from `example/`.
- `build.toml`, at the root of a repository: its steps (`lean`, `julia`) and its checks (`personal-data`), all to be stated. They replace the tests on the existence of `lean/` and `code/`. For ocourses/demo-course.dev#53.
- The filter, the templates and the scripts of the pages are read from the engine, installed in `render/engine/` at every assembly; the views of the engine are the defaults, which `views/<name>.toml` of the repository replaces. A repository keeps no copy of them.
