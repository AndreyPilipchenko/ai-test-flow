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
| **Spec checks** | One script, `traceability.ts`, checks both spec format and links | Both read the same files |

## How test results are named

| Outcome | Meaning |
|---|---|
| `passed` | The test passed |
| `failed` | An assertion in the test itself failed. The only outcome that suggests a product defect |
| `blocked` | The setup check failed, or the test was skipped or never ran |
| `timeout` | The test ran out of time |
| `cancelled` | The run was interrupted |
| `error` | Anything else, such as a refused connection or an email that never arrived |

## Known limits

- If the application breaks during a test, an assertion on the broken response still counts as `failed`. Tests must therefore raise a plain error for preparation steps and keep assertions for the acceptance criteria.
- Redaction covers sensitive field names and known values. A secret with an unknown value in an unlabeled place is not found.
- The finding check proves that a quote exists, not that the reasoning is right.
