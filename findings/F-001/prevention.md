# Prevention: F-001

**What now catches it:** [TC-001](https://github.com/AndreyPilipchenko/ai-test-flow-tests/blob/main/specs/SPEC-001-transcript-privacy/test-cases.md) runs in every pull request of both repositories. It searches the headers, HTML and text of the transcript email for the agent's sign-in address, and checks the sender of the reply.

**Proof that it catches it:** it failed on v4.20.0 and passed on v4.20.3; see [bug.md](bug.md).

## What could still get through

| Gap | Suggestion | Status |
|---|---|---|
| Pull requests test only v4.20.3. A newer Chatwoot version could bring the bug back | Run **Checks** on a new version before using it here | Proposed |
| SPEC-001 covers only the "friendly" sender name, not "professional" | Add a criterion and a case for it | Done: TC-002 [failed on v4.20.0](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51853929575), where the email named the agent, and [passed on v4.20.3](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51853926967) |
| Only the transcript is checked. We have not looked at other emails to customers | Decide in the spec whether they need the same rule, then add cases | Proposed |

A person decides on each suggestion. The first two need no new tool.

**Not analysed:** why the bug got into Chatwoot. We tested it from the outside and didn't review its code.
