# Data model: Test repository

## Where things live
| Test repository | Main repository |
|---|---|
| `specs/`, `tests/`, `src/`, `resources/`, `harness/` | `scripts/`, `policy/`, `src/core/`, `findings/`, `agents/`, `aut/` |

In the main repository, `ai-test-flow-tests/` is an ignored folder that holds a clone of the test repository.

## Case change
A pull request in the test repository that touches `specs/SPEC-*/`.

| Other files in it | Result |
|---|---|
| None, or only deleted | Accepted. The changed case files and the tests that name their cases are listed |
| Added or changed, anywhere outside `specs/` | Rejected, with the names of those files |

A renamed file counts as one deleted and one added.

## Evidence (`run.json`)
`commit` stays the commit of this repository, because bug approval compares it. New: `testsCommit`, the commit of the test repository.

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

If several tests name a case and one of them records another fingerprint, the case is outdated.

## Case fingerprint
The first 8 characters of a SHA-256, calculated from:
1. the rows of the case in `test-cases.md`, from its own row to the next case or the end of the file
2. the lines of the criteria it covers in `spec.md`

Before that, line endings and repeated spaces are made equal, and spaces around table cells are removed.

A test records it next to its tag: `{ tag: '@TC-001', annotation: { type: 'case', description: 'TC-001 1a2b3c4d' } }`

## Case status in the evidence (`cases.json`)
For each case: `id`, `status`, and `fingerprint`, the current one. Closing a bug requires `automated` for its case.
