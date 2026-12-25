# 0007: Approve findings, bugs and specs in Slack

- **Date:** 2026-12-26
- **Status:** accepted when this pull request is merged. A trial decides whether it can be built as described

## Decision

1. **Findings, bug filing and closing, specs and test cases are approved in Slack,** with a small bot of our own.
2. **GitHub stays the place that keeps each approval.** Every approval is a workflow that waits. The bot shows the text and passes on the answer.
3. **Finished records are merged together** in one pull request, for example weekly.
4. **Tests, code, rules and workflows stay in pull requests,** because people need to compare lines there.
5. **Findings stay in Git for now.**

The full design is in [spec 004](../features/004-slack-approvals/spec.md).

## Why

One bug, F-001, needed four pull requests and two approvals:

| Step | New decision? |
|---|---|
| Accept the finding (#29) | Yes |
| Approve filing the bug | Mostly the same text again |
| Record that it was filed (#30) | No |
| Approve closing the bug | Yes |
| Record that it was closed (#31) | No |
| Prevention note (#33) | Partly |

With several teams and hundreds of findings, most reviews would hold no decision.

## Options for approving

| Option | Result |
|---|---|
| **Our own Slack bot** | **Chosen.** Shows the full text where people already are |
| GitHub's app for Slack or Teams | Almost no work, but the full text is probably one click away, and it does not cover specs |
| Approval website | Best overview for many teams, and the most work. Planned for later, on the same waiting steps |
| Azure DevOps board | Bugs would exist before anyone approved them |
| GitHub Issues | Bots can set labels too, so each approval would need its own check |

## Options for storing findings

Moving files would not remove a single review, so storage was not the problem. F-001 takes 470 KB, 97% of it evidence, and 67 KB compressed.

| Option | Result |
|---|---|
| **Git** | **Kept.** History and review for free |
| Azure Blob Storage, as files or a website | Works, for less than 5 US cents a month with 100 findings (price list of 2026-12-26). Needs new access rules and checksums |
| Azure DevOps | Visitors cannot see it: [projects can no longer be made public](https://learn.microsoft.com/en-us/azure/devops/organizations/projects/public-projects-retirement?view=azure-devops) |
| GitHub Releases | Reserved for real releases of the suite |

We look at this again when evidence makes the repository slow, or when the portfolio needs a website for findings.

## Consequences and limits

- **One protection becomes weaker on purpose.** Someone who controls the owner's Slack account, or the computer that runs the bot, could approve a request that the owner started. Until now this needed the owner's GitHub account.
- Added on 2026-12-26: the agent bot may also start a request, after the owner pressed Continue in Slack. GitHub cannot check that press, so the approval on the exact text stays the only protection against a wrong bug.
- An app gets the right to merge in the test repository. GitHub cannot limit it to specs; our workflow does. No app may merge in `ai-test-flow`.
- If the bot does not run, everything waits.
- How visitors of the portfolio see the bugs in the private Azure DevOps project is still open.
