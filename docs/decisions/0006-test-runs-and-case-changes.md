# 0006: Tests run in the test repository, and only pull requests change cases

- **Date:** 2026-12-25
- **Status:** accepted when this pull request is merged

## Decision

| `ai-test-flow` | `ai-test-flow-tests` |
|---|---|
| Agents, findings, bug approval | Specs, test cases, tests, our harness |
| The code that judges a run: results, masking, report, checks | **Runs the tests** and keeps their evidence |
| | Later: the exchange of test cases with Azure DevOps |

1. **Proof comes from the test repository.** Bug approval accepts only runs that the owner started there on `main`. Each run downloads the judging code from `main` of `ai-test-flow`.
2. **The harness reads cases and may draft them locally.** Its commands that write to Azure DevOps or Jira are removed from our copy.
3. **A test records the fingerprint of its case.** If the case changes, the test is shown as outdated, and a bug cannot be closed with it.
4. **One test file covers one case,** so that a case can be removed together with its test.
5. **The exchange with Azure DevOps is our own code in the test repository,** without AI. This replaces point 4 of [0005](0005-test-repository.md).

## Why

| Question | Finding |
|---|---|
| **Why keep the judging code here?** | A change to a test or the harness cannot weaken the rules that judge it |
| **Why remove commands from the harness?** | They change cases in Azure DevOps directly. Whoever runs the command can give the approval code it asks for |
| **Why not use the harness for the exchange?** | It cannot compare both sides, notice deletions or open a pull request, and it needs a person for each write. Details: [research](../features/003-test-repository/research.md) |
| **Why run the exchange next to the cases?** | It starts right after a merge, and its pull requests stay in one repository |

## How a case changes

| Change | What happens |
|---|---|
| **Here in Git** | Pull request with only specs. Its tests are listed and shown as outdated |
| **In Azure DevOps** (later) | The bot opens the same kind of pull request. Nothing changes until the owner merges it |
| **After the merge** | Azure DevOps is updated from `main`. The harness updates the test in a second pull request |
| **A case is removed** | The pull request may delete its test too. A case that a finding names cannot be removed |

## Consequences and limits

- The Azure DevOps key will sit in the repository where the harness and tests change. Only `main` may use it, and no harness or test code runs next to it. The spec of the exchange must also make sure that no key there can change `ai-test-flow`.
- `ai-test-flow` still runs Chatwoot in its own pull requests, to try changes to the judging code. These runs are never proof.
- Whether bug approval can read evidence from the other repository without another key is not tested yet.
- A test can be weakened without a change to its case. Only the owner's review stops it.
- **Decided 2026-12-29:** both were tried on the same requirement, and new cases come from [an agent of our own that uses the harness](../features/008-test-cases/spec.md). The rules and the check live in the harness, and code runs the steps.
