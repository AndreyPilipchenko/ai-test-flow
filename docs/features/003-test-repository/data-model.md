# Data model: Tests and harness

## Where things live
| Folder | Content |
|---|---|
| `specs/` | Requirements and test cases |
| `automation/` | Test project: `tests/`, `src/`, `resources/`, settings and instructions of the harness |
| `harness/` | Our copy of the harness |
| `scripts/`, `policy/`, `src/core/`, `.github/` | What judges a run or a pull request |

`npm` installs `harness/` into `automation/node_modules/` as real files. The harness refuses to run from a link.

## Case change
A pull request that touches `specs/SPEC-*/`.

| Other files in it | Result |
|---|---|
| None, or only deleted | Accepted. The changed case files and the tests that name their cases are listed |
| Other `.md` files in `specs/` | Accepted |
| Added or changed, anywhere else | Rejected, with the names of those files |

A renamed file counts as one deleted and one added.

## Evidence (`run.json`)
`commit` is the commit of this repository. `testsCommit` is no longer written.

## Report data
| File | Contains |
|---|---|
| `*-result.json` | One test: name, status, steps, errors, parameters |
| `*-attachment.*` | Text recorded by a test, or Playwright's error description |

States: raw → masked → report → searched → published. Any failure leads to: all deleted, nothing published.

## Case status
| Has a test | Recorded fingerprint | Has a result in this run | Status |
|---|---|---|---|
| no | – | – | planned |
| yes | current | yes | automated |
| yes | other | yes | outdated |
| yes | missing or not readable | – | error |
| yes | any | no | error |
| had one on `main`, now none | – | – | error, unless the case is gone too |

If several test files name a case and one of them records another fingerprint, the case is outdated. A test file that names no case, an unknown case or more than one case is an error.

## Case fingerprint
The first 8 characters of a SHA-256, calculated from:
1. the rows of the case in `test-cases.md`, from its own row to the next case or the end of the file
2. the lines of the criteria it covers in `spec.md`

Before that, line endings and repeated spaces are made equal, and spaces around table cells are removed.

A test records it next to its tag: `{ tag: '@TC-001', annotation: { type: 'case', description: 'TC-001 1a2b3c4d' } }`

## Case status in the evidence (`cases.json`)
For each case: `id`, `status`, and `fingerprint`, the current one. Closing a bug requires `automated` for its case.
