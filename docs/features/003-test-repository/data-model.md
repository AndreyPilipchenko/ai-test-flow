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
| Has a test | Has a result in this run | Status |
|---|---|---|
| no | – | planned |
| yes | yes | automated |
| yes | no | error |
| had one on `main`, now none | – | error, unless the case is gone too |
