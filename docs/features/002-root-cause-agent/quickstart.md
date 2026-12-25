# Quickstart: prove that it works

**Needs:** Docker, Node 24, Python 3.12 or newer, uv, and a Claude sign-in in the agent container.

```text
gh run download 51832265544 -R AndreyPilipchenko/ai-test-flow-tests -n evidence -D test-results/failed
gh run download 51832255100 -R AndreyPilipchenko/ai-test-flow-tests -n evidence -D test-results/passed
uv run --project agents python -m unittest discover -s agents
```

## Without the model (automated tests)

| # | Do | Expect |
|---|---|---|
| **1** | Case that passed, unknown case, existing finding | Refused, no model call |
| **2** | Planted known secret; planted unmasked `password=` field | Refused, no model call, the secret is not printed |
| **3** | Fake model: invented quote, quote too short, wrong file | Sent back; not in the draft |
| **4** | Fake model: leading cause disproved with a real quote; without one | Next round; doubt only |
| **5** | Fake model: always wrong | "unknown" after 3 rounds |
| **6** | Each row of "What a second run proves", and the same with one condition broken | Confirmed; probable with the reason |
| **7** | Cost limit, time limit, call fails, wrong format | Cancelled without draft; wrong format uses a round. The run record exists each time |
| **8** | First message of the call offers another tool | Stops at once |

## With the model

| # | Do | Expect |
|---|---|---|
| **9** | From the container, open GitHub and Azure DevOps; look for `.env` | Blocked; not there |
| **10** | The five example cases of SC-001, then each with `--plain` | At least four expected types; both results published |
| **11** | The failed run alone, then with the passed run | Probable product defect; confirmed |
| **12** | Take a cause from the draft and find its line in the evidence | Under one minute |
| **13** | `node scripts/check-finding.ts findings/F-001` and the bug preview | Accepted |

**Expected cost of rows 10 and 11:** at most 2 dollars a run, so at most 24 dollars for 12 runs. The real amount is probably much lower, but isn't measured yet.

The expected answers for row 10 are written down before the first run, kept away from the agent, and published with the results.
