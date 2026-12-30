# The format of `checks.json`

`./build test` writes `out/internal/checks.json`: what each check of the repository found, for a program to read. Its reader is the plugin `audits` (ocots/claude-plugins#15), which leaves to the machine what the machine has checked. The file is written by `tools/build.py` (`write_checks`), with the results that the assembler gives for the text in each language; the list of the checks is in `tools/assembler/assembler/checks.py`.

The file is removed when `./build test` starts and written when it ends, also when a check fails. No file: `./build test` never ran here, `./build clean` removed it, or `build.toml` cannot be read.

A complete example is [`tests/contract/checks.json`](../tests/contract/checks.json). The test `tests/test_checks.py` checks that the engine writes it, and that the tables below give exactly its fields.

## The file

| Field | Type | Meaning |
|---|---|---|
| `format` | integer | 1; it changes when a reader has to change |
| `engine` | text or `null` | the version of the engine; `null` when `tools/` is not a submodule |
| `commit` | text or `null` | the commit of the repository when the checks started; `null` outside git |
| `modified` | boolean or `null` | whether files differed from that commit |
| `checks` | list | every check of the engine, always all of them, in the same order |

When `commit` is not the current one, or `modified` is true, the text may have changed since.

## A check

| Field | Type | Meaning |
|---|---|---|
| `checks[].name` | text | its name, which does not change |
| `checks[].rule` | text or `null` | the rule of ocourses/conventions that it checks, in whole or in part: `regles.json` says with what guarantee |
| `checks[].status` | text | `ran`, `failed` or `skipped` |
| `checks[].reason` | text, optional | why it was skipped |
| `checks[].findings` | list | what it found; empty when it found nothing |
| `checks[].ignored` | list, optional | the exemptions that the author wrote for this rule |
| `checks[].ignored[].file` | text | the file of the exemption |
| `checks[].ignored[].reason` | text | the reason that the author gives; empty when there is none |

- `ran`: to its end, in every language. Without findings, there is nothing to report.
- `failed`: it found an error, which stopped the build.
- `skipped`: it is off, it does not apply, or an earlier check stopped the build. Nothing can be concluded, even without findings. When the build stopped in one language, a check already done in another is `skipped` and keeps what it found.

## A finding

| Field | Type | Meaning |
|---|---|---|
| `checks[].findings[].level` | text | `error` (it stops the build) or `warning` |
| `checks[].findings[].language` | text, optional | the language of the text, for a check of the text |
| `checks[].findings[].label` | text, optional | the label of the block, or else of the section |
| `checks[].findings[].file` | text, optional | the source file, from the root of the repository |
| `checks[].findings[].message` | text | the sentence shown in the terminal, except for a check that `./build` runs itself: there, the command that failed |

A chapter that is not translated is read in both languages: the same finding is there once for each.

**Personal data.** The check `personal-data` gives the number of files refused, not their names: a path may hold the name of a student, and an audit copies what it reads into a report. `./build test` names them in the terminal.
