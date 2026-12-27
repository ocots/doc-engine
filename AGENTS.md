# Instructions for agents

Language of this repository: English. The code imported from ocourses/demo-course.dev still has comments, messages and tests in French: translate them when you change them, not in a pass of their own.

The rules common to the author's repositories are in `rules/RULES.md` (submodule agent-rules): read them first.

- **The engine knows no repository that uses it.** What differs between two repositories is an option, and only when the difference is real.
- **Run `bin/test` before every push**: it copies the engine into a temporary host repository (`example/`) and runs every test there, then assembles the example of each kind (`kinds/`).
- The format of `numbering.json` is a contract ([`docs/numbering.md`](docs/numbering.md)): a change of it goes with its example and its document.
- No personal data, in the example and the tests included: names and addresses are made up.
