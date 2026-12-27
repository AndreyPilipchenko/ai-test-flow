# Data model: Root cause agent

## Input

| Item | Rule |
|---|---|
| **First run** | Folder with `outcomes.json`, `cases.json`, `run.json` and `logs/`. `outcomes.json` and `cases.json` may be missing after a crash |
| **Second run** | Optional, same form |
| **Spec and case** | Read from the test repository at the `testsCommit` of the first run, so they match the tested state |
| **Case** | Did not pass in the first run. Refused if it passed, or is absent from a complete run |

## Selected evidence

In this order, up to 60,000 characters:
1. the spec and the case, the result of the case, the run's errors, state of the application, versions, and the same from the second run
2. log lines with a warning or error, from the start of the run to 5 seconds after the check of the application
3. the other log lines of that time, except health checks

Within 2 and 3, the lines closest to the failure come first. The model can only find logs of the second run by search.

Every line keeps its file name and line number. Whatever does not fit is counted per file and listed in the draft as not read.

## Cause (answer of the model)

| Field | Rule |
|---|---|
| `route` | product-defect, test-defect, environment, requirement-changed or unknown |
| `summary` | One or two sentences |
| `evidence` | 1 or more of `{ file, quote, supports }`; at least one supports |
| `check` | What would prove or disprove it |

The answer holds 1 to 3 causes, best first, and up to 3 search texts for more evidence. It has no field for "confirmed".

## Review (answer of the second request)

`{ disproved, reason, quotes, doubts }`. "Disproved" counts only with at least one real quote. Doubts go into the draft.

## Several failed tests

| Answer | Form | Checked by code |
|---|---|---|
| **Overview** | `{ groups }`, lists of test names | Sets only the order. One test of each group comes first. Forgotten tests are added, invented ones ignored |
| **Same cause** | `{ finding, quote, reason }`; `finding` is null in doubt | The finding was offered, and the quote is in the errors of this test in `outcomes.json`. Otherwise the test gets a full analysis |

Offered are the leading causes found in this run, and the findings of the same Chatwoot version. Never offered: "unknown", and a product defect for a test that did not fail at a check on a healthy application.

## Rules checked by code

| Rule | If broken |
|---|---|
| Each quote has at least 10 characters and exists in the named file | Leading cause: sent back with the reason. Another cause: dropped |
| A product defect needs a failed check, not a timeout or crash, and a healthy application. A second run does not change this | Cause sent back |
| `unknown` is never confirmed | Always "probable" |
| Answer in the wrong form | Round counts, reason sent back |

## What a second run proves

It must cover the same case, with the same fingerprint, and both the case and the health check of the application must have passed.

| Cause | Chatwoot version | Test commit | Also |
|---|---|---|---|
| **Product defect** | Different | Same | The first run failed at a check on a healthy application |
| **Test defect** | Same | Different | |
| **Environment** | Same | Same | The application was not healthy in the first run |
| **None** | Same | Same | The application was healthy in the first run: proves only that the behaviour is intermittent |
| **Requirement changed, unknown** | Never confirmed | | |

Only a cause that also survives the review is called "confirmed". Code takes the proof quote from the second run's result. In every other case the draft says why it stays "probable".

## Steps and results

```text
loaded ─► proposed ─► checked ─► reviewed ─► written
   │          ▲           │          │
   │          └── sent back, if rounds remain
   ▼                      ▼
refused            "unknown", after 3 rounds
```

| Result | Meaning | Draft? |
|---|---|---|
| `finished` | A cause passed both checks | Yes |
| `unknown` | None did | Yes, with what is missing |
| `refused` | Wrong input, secret found, or draft exists | No |
| `cancelled` | Cost or time limit, stopped by the owner, or model not reachable | No |

## Draft finding

`finding.json` as the existing check expects (`id`, `case`, `spec`, `causes`, `affectedVersion`, `fixedVersion`, `ai`), plus:

| Field | Content |
|---|---|
| `status` | Always "open". Bug approval changes it |
| `criteria` | The criteria that the leading cause names, or all that the case covers |
| `causes[].evidence[].line` | Line number, set by code |
| `causes[].nextCheck`, `causes[].whyProbable` | For a probable cause |
| `alsoCases` | Other tests with the same cause: `{ case, file, quote, line }` for each |
| `intermittent` | True if the test failed and passed with nothing changed. Set by code |
| `application` | State after the test |
| `doubts`, `notRead` | From the review, and from the selection |
| `ai` | `model`, `durationSeconds`, `costUsd`, `result`, number of rounds and calls, checksum of the instructions |

`evidence/` holds the first run with `spec.md` and `test-cases.md` as they were tested, and `evidence/second/` the second. The HTML report is not copied. `bug.md` exists only for a product defect: title, version, steps, expected, actual, cause with "probable" or "confirmed", evidence.

`task.md` exists only if the leading cause is unknown: title, what failed, what was ruled out, what is missing, next check.

`finding.md` is the page for a person. Code makes it from `finding.json` and the test's error, with a link from each quote to its line. A test fails if a committed page is out of date.

## Run record (`agent-runs/<time>/run.jsonl`)

One line per step: name, round, result, duration, cost, tokens, number of extra searches. For several failures also the result of each test: full analysis, same cause as, or not analysed. The last line holds the limits. It is written after each step, so it also exists after a failure. The watcher adds the owner's answers: Investigate, Continue and Cancel (stored as `keep-private`). `stats.py` calculates the statistics from this file, and takes the leading cause and the lines not read from the results next to it. Requests, answers and a copy of the evidence are stored next to it, on the owner's computer only. After a refusal nothing is kept, because refused evidence may hold a secret.
