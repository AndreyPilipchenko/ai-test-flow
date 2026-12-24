# 0002: Choices for the first full loop

- **Date:** 2026-12-24
- **Status:** accepted when this pull request is merged

M1a takes one Chatwoot bug, [#10824](https://github.com/chatwoot/chatwoot/issues/10824), from requirement to closed bug.

## Decisions

| Topic | Decision | Reason |
|---|---|---|
| **Test tool** | One more limited attempt with the test harness, then a person decides whether to keep it | Its only trial so far was a small UI case. This one is an API call plus a captured email |
| **Approving bug writes** | A GitHub environment with a required reviewer | The public run page shows who approved which text |
| **Azure DevOps token** | A new one that covers work items only, stored as an environment secret | The wider M0 token must not leave the owner's computer |
| **Pull request author** | The owner for setup, scripts, workflows and specs. The bot for tests and root cause and bug records | GitHub does not let authors approve their own pull requests |
| **Evidence** | Only the redacted `evidence/` folder leaves a run. No traces or HTML reports | They can hold session tokens |
| **What a failure means** | Root cause analysis decides, not the test or the outcome | Tests stay simple, and a failure during an outage is analysed instead of hidden |
| **Spec checks** | One script, `traceability.ts`, checks both spec format and links | Both read the same files |

## How test results are named

| Outcome | Meaning |
|---|---|
| `passed` | The test passed |
| `failed` | An assertion in the test itself failed |
| `blocked` | The setup check failed, or the test was skipped or never ran |
| `timeout` | The test ran out of time |
| `cancelled` | The run was interrupted |
| `error` | Anything else, such as a refused connection or an email that never arrived |

An outcome says what happened, not why. If the application breaks during a test, the result may be `failed` although the product rule was not broken.

## From failure to decision

1. **Collect:** after every test that ran and did not pass, the reporter records whether the application responds, with its database and queue status. The evidence adds container states and timestamped logs of the whole run.
2. **Analyse:** the root cause agent reads all of it and proposes causes. Tests do not try to work around a broken application.
3. **Decide:** a person decides what to do with the result after the analysis.

As a safeguard, `check-finding.ts` accepts a product defect without a proving check only if an assertion failed while the application was healthy.

## Known limits

- The state check runs right after the test, so a short outage may already be over. The logs then have to show it.

- The finding check proves that a quote exists, not that the reasoning is right.
