# 0005: Specs, tests and our own harness in the test repository

- **Date:** 2026-12-25
- **Status:** accepted. Point 4 and where tests run are changed by [0006](0006-test-runs-and-case-changes.md)

## Decision

[ai-test-flow-tests](https://github.com/AndreyPilipchenko/ai-test-flow-tests) holds the Chatwoot specs, test cases, tests and our own copy of [iTestFlow-Harness](https://github.com/iTestFlow/iTestFlow-Harness). This repository keeps what judges them: result recording, masking, reports, checks, findings and bug approval.

1. **No link between the repositories.** Runs here download the newest `main` of the test repository, and the evidence names its commit.
2. **A case and its test never change in the same pull request.** The check for this runs from `main` of this repository.
3. **The harness is ours.** We start from release 5.1.0, keep its MIT licence, and change it as needed.
4. **The planned exchange of test cases with Azure DevOps** keeps its code here, next to the other Azure DevOps code. A small workflow in the test repository starts it.

## Why

| Question | Finding |
|---|---|
| **Is the harness useful?** | It wrote the test for bug #10824 in one attempt: 17 minutes, about 7 US dollars. The test passed on the fixed version, failed on the buggy one, and failed for each of five altered emails |
| **Why not keep the release?** | It is a sealed archive of 19 MB. We cannot add missing parts, and it changes fast: 10 releases in about a month, one of them a new major version |
| **Why not a separate fork?** | A third repository with its own releases, and an update step for each change |
| **Why remove the link?** | It made every test change need a second pull request, although the change had already run against Chatwoot |
| **Why move the specs too?** | A criterion fails the checks without its case, and a case without its criterion. In two repositories, each would wait for the other |

## Consequences

- One pull request is enough for a test change. A changed expectation needs two: first the case, then the test.
- The bot's key is no longer needed in the test repository.
- A run here can change because the tests changed. The evidence shows both commits.
- We maintain the harness ourselves. New releases are read, and useful parts are copied by hand.
- Unused parts, such as Jira and database support, are removed in small steps, because the code for writing tests loads some of them.

## Known limits

- The workflow that starts the checks lives in the test repository, and GitHub runs the version of the pull request. A pull request could therefore leave a check out. It is risk tier T3, and only the owner's review stops it. The same is true for the workflow in this repository.
- The release was tried on one test case only.
- Whether the harness works from our copy is tested before the archive is removed.
- After a case changes, nothing forces its test to follow. The case is shown as outdated until its test is reviewed, and such a run cannot close a bug. This shows that someone looked again, not that the test is right.

This replaces the first design of [spec 003](../features/003-test-repository/spec.md), a submodule whose link the bot updated. It was built and worked.
