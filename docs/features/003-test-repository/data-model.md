# Data model: Test repository

## Link
The submodule entry `ai-test-flow-tests`: one commit of the test repository. Only a merged pull request changes it.

## Link update
| Part | Rule |
|---|---|
| Branch | Always `bot/update-tests-link`, rebuilt from the newest `main` |
| Change | Only the entry `ai-test-flow-tests` |
| Commit | The newest commit of the test repository's `main` at the time of the run |
| Number open | At most one |

States: none → open → moved to a newer commit (any number of times) → merged, or closed by the owner. After closing, the next merge or a start by hand opens a new one.

## Evidence (`run.json`)
`commit` stays the commit of this repository, because bug approval compares it. New: `testsCommit`, the commit of the test repository.

## Report data
| File | Contains |
|---|---|
| `*-result.json` | One test: name, status, steps, errors, parameters |
| `*-attachment.*` | Text recorded by a test, or Playwright's error description |

States: raw → masked → report → searched → published. Any failure leads to: all deleted, nothing published.

## Case status
| Has a linked test | Has a result in this run | Status |
|---|---|---|
| no | – | planned |
| yes | yes | automated |
| yes | no | error |
| had one on `main`, now none | – | error, unless the case is gone too |
