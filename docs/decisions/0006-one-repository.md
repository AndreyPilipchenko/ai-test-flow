# 0006: One repository, and who may change test cases

- **Date:** 2026-12-25
- **Status:** accepted when this pull request is merged

## Decision

Specs, tests, our copy of the harness and the checks live in this repository. `ai-test-flow-tests` is archived.

1. **Folders:** `specs/` stays. Tests go to `automation/`, the harness to `harness/`.
2. **A case changes only in `specs/`, in its own pull request.** The check runs from `main`.
3. **The harness reads cases and never writes them.** Its commands that write to Azure DevOps or Jira are removed from our copy.
4. **A test records the fingerprint of its case.** If the case changes, the test is shown as outdated, and a bug cannot be closed with it.
5. **One test file covers one case,** so that a case can be removed together with its test.

## Why

| Question | Finding |
|---|---|
| **What did the second repository protect?** | Nothing that the checks from `main` do not already protect here |
| **What did it cost?** | An extra pull request per change, a bot key, a second set of rules, and a fixed order between repositories |
| **Why remove commands from the harness?** | They change cases in Azure DevOps directly. The approval code they ask for can be given by whoever runs the command |
| **Why is `automation/` a separate project?** | At the root, the harness would add its rules and about 50 skill links to those of this framework |

## How the parts work together

| Change | What happens |
|---|---|
| **A case, here** | Pull request with only specs. Its tests are listed and shown as outdated |
| **A case, in Azure DevOps** (planned sync) | The bot opens the same kind of pull request. Nothing changes here until the owner merges it |
| **After the merge** | The sync updates Azure DevOps from `main`. The harness updates the test in a second pull request |
| **A case is removed** | The pull request may delete its test too. A case that a finding names cannot be removed |
| **Only formatting differs** | The sync must ignore it, or it would mark tests as outdated without a reason |

## Known limits

- GitHub runs the workflow file of the pull request, so a pull request could leave a check out. It is risk tier T3, and only the owner's review stops it.
- A test can be weakened without a change to its case. Only the owner's review stops it.
- An AI agent with file access can edit any file, also in `specs/`. The check stops a mixed pull request, not a wrong case in a pull request of its own.
- An outdated test still runs and can pass. It cannot close a bug.
- We maintain the harness ourselves. The repository grows by about 8 MB.
