# ai-test-flow

A portfolio project showing how a B2B SaaS team could use AI in quality work while people keep the decisions that matter.

> **Status: early work.** Two known Chatwoot bugs went from a failed test to a closed bug, the second with every decision made in Slack. The knowledge base, the review of new specs and an agent that writes test cases work too.

## Goal

```text
spec → cases → tests → finding → root cause → bug or test repair → verified → closed → prevention
```

Every step should be traceable, and a person decides three things: the spec, the merge, and any action in an outside system.

The company in the scenario is fictional. The application under test is real: [Chatwoot](https://github.com/chatwoot/chatwoot) Community Edition.

## What works today

| Part | What it does | Tried on |
|---|---|---|
| **Test writing** | An AI in a container writes a Playwright test for one approved case, with a person | Two tests. Eight more were written with Claude Code outside the container |
| **Root cause agent and watcher** | Explain a failed run with quotes from its evidence | Five example cases, two real bugs: [results](docs/features/002-root-cause-agent/results.md) |
| **Approvals in Slack** | Show findings, bugs and changed specs, and pass on the owner's decision | One bug from start to end |
| **Knowledge base** | Answers questions with quotes and links, in Slack or the terminal | 40 questions. The right place was among the passages for 39, but only 5 of 24 answers [are judged](docs/features/006-knowledge-base/results.md) |
| **Requirement review** | Lists gaps, conflicts and untestable points of a new spec, and suggests wording from the owner's answers | 8 of 10 planted problems found, and one real spec: [results](docs/features/007-requirement-review/results.md) |
| **Test case agent** | Writes draft cases for a spec, shows which step proves each criterion, changes them as the owner asks, and writes the file after a yes | 8 of 10 faults would be noticed, judged by reading only. Three real cases merged after one correction. Not used for a completely new spec yet: [results](docs/features/008-test-cases/results.md) |

**Next:** the first completely new spec whose cases come from this agent. The rest is under [milestones](#milestones).

## How it works

| Step | What happens | Who decides |
|---|---|---|
| **1. Spec and cases** | A spec lists what must be true, as numbered criteria (`AC-1`). An AI agent can review its draft first. Test cases (`TC-001`) say how to check them. Both change only in their own pull request, apart from tests | A person approves the exact change in Slack, or merges it |
| **2. Test** | An AI writes a Playwright test for one approved case. The test records a fingerprint of the case. If the case changes later, the test is shown as outdated | A person reviews and merges |
| **3. Run** | The owner starts the tests against a fresh Chatwoot with made-up data. The run keeps its results, logs and a report, with known secrets masked | Playwright decides pass or fail, never AI |
| **4. Root cause** | A watcher on the owner's computer notices the failed run. If the failure is new, an AI agent proposes causes, with exact quotes from the evidence. Code checks that each quote exists. A second AI request tries to disprove the leading cause | A person publishes the draft, keeps it private or asks for a new version |
| **5. Bug** | A workflow prepares the exact bug text and waits, and a bot shows it in Slack. Only after the approval does the workflow write to Azure DevOps, once, and store a receipt. If the cause is unknown, it creates an investigation task instead | A person approves in Slack |
| **6. Retest and close** | The same test runs on the fixed version. The bug can be closed only with a run that passed and used the current case. If another test failed there, the request warns about it | A person approves in Slack |
| **7. Prevention** | A note says what catches the bug from now on, and what could still get through | A person decides what to do next |

### Words used here

| Word | Meaning |
|---|---|
| **Evidence** | The masked results, logs and versions of one run. It names the exact commits of both repositories |
| **Finding** | The explanation of one failed test, for example F-001, with its evidence |
| **Probable or confirmed** | A cause is "confirmed" only if a second run proves it. Code decides this, not the AI |
| **Receipt** | The record of one approved change in Azure DevOps: who approved it, when, and the fingerprint of the text |

### Decisions in Slack

```text
failed run → watcher → AI agent → message in Slack → draft published → exact bug text in Slack → Azure DevOps
                                  Continue, Cancel or                  Approve, Reject or
                                  Request changes                      Request changes
```

- **The watcher** reads each failed run that the owner started. It names the findings that explain a failure already. Up to three new failures (set in [agents/config.toml](agents/config.toml)) start the agent at once; for more, it asks first.
- **The bot** shows messages and passes on the owner's answer. It uses no AI, cannot change files, and accepts only one Slack account.
- **An approval** counts for exactly the text that was shown. GitHub keeps the decision, and the workflow checks the text again before it writes.
- **Request changes** sends the agent a note. It rewrites only the text, or repeats the whole analysis with the note as a hint. The note never counts as evidence, and the new version needs the same decisions again.
- **Rerun** repeats the same tests of a failed run once, to see whether the failure is stable. The failed run and its finding stay as they are.
- **`/stats`** shows how the agent worked: rounds, time, cost, tokens and why answers were sent back. `/stats F-002` shows one finding. Only the owner sees it.
- **`/ask`** answers a question from the documentation, findings, specs, tests and the Chatwoot help center, with a quote and a link for each statement, or says that it has no information. It draws additional cost.

Both programs run on the owner's computer: [start the watcher](agents/README.md), [start the bot](approvals/README.md), [set up Slack and GitHub](docs/features/004-slack-approvals/quickstart.md).

#### Start a request by hand

After a rejection, or without the watcher. The bot must be running.

1. Open [Publish bug](https://github.com/AndreyPilipchenko/ai-test-flow/actions/workflows/publish.yml) and choose **Run workflow** on `main`.
2. Enter the finding, for example `F-002`, and the action: `file` for a bug, `task` if the cause is unknown, `close` to close the bug.
3. Only for `close`, enter the number of the passing run of **Checks** as the retest run.
4. The request arrives in Slack with new buttons. Nothing is written before Approve.

Start a new run instead of **Re-run jobs** on the old one. A finding whose stored receipt shows that the action was done already is refused.

### Two repositories

| Repository | Holds |
|---|---|
| **ai-test-flow** (this one) | Agents, findings, approvals, the Chatwoot setup, and the rules that judge a run |
| **[ai-test-flow-tests](https://github.com/AndreyPilipchenko/ai-test-flow-tests)** | Specs, test cases, tests, and the tool that helps write them. It runs the tests |

They are separate so that a change to a test cannot loosen the rules that judge it.

### What keeps the AI in its place

- The agents in `agents/` have no tools. They get text and return an answer; code does the rest. The test case agent is the one exception: it may read a copy of the test repository, but not write or run anything.
- Agents run in containers without the owner's passwords, and can reach only a few allowed sites.
- No workflow writes to Azure DevOps before the owner approves the exact text. If the text changes after the preview, the write is refused.
- Checks for a pull request come from the main branch, so a change cannot switch off its own checks. The workflow files that start them are the exception, and get the closest review.

## Follow the first bug

[Chatwoot #10824](https://github.com/chatwoot/chatwoot/issues/10824): when an agent emails a conversation transcript, the customer sees the agent's private sign-in address. The bug was already public and fixed, so this shows the process, not a new discovery.

1. **What should happen:** read [SPEC-001](https://github.com/AndreyPilipchenko/ai-test-flow-tests/blob/main/specs/SPEC-001-transcript-privacy/spec.md) and its [test case TC-001](https://github.com/AndreyPilipchenko/ai-test-flow-tests/blob/main/specs/SPEC-001-transcript-privacy/test-cases.md).
2. **The test:** [ConversationTranscriptTests.spec.ts](https://github.com/AndreyPilipchenko/ai-test-flow-tests/blob/main/tests/ConversationTranscriptTests.spec.ts).
3. **It fails on v4.20.0:** [run 51832265544](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51832265544). The email shows `agent.a.private@staff.example.test` instead of the support address.
4. **Why:** [finding F-001](findings/F-001/finding.md). Each quote links to its line in the evidence.
5. **The bug:** its [text](findings/F-001/bug.md), the [approved run](https://github.com/AndreyPilipchenko/ai-test-flow/actions/runs/51844302651) and the [receipt](findings/F-001/receipts/file.json). The Azure DevOps project is private, so the receipts stand in for the bug itself.
6. **It passes on v4.20.3:** [run 51832255100](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51832255100).
7. **Closed:** the [approved run](https://github.com/AndreyPilipchenko/ai-test-flow/actions/runs/51846226689) and the [receipt](findings/F-001/receipts/close.json).
8. **What now:** the [prevention note](findings/F-001/prevention.md).

**The second bug** took the same way with the approvals in Slack: [finding F-002](findings/F-002/finding.md), where the transcript names the agent instead of the business. It was [filed](https://github.com/AndreyPilipchenko/ai-test-flow/actions/runs/51969440836) and [closed](https://github.com/AndreyPilipchenko/ai-test-flow/actions/runs/51978033549) as bug 3.

GitHub deletes the evidence files of a run after 90 days. The finding keeps its own copy.

## What is not proven

- The root cause agent was tried on five example cases, once each. It found the expected cause every time, but so did one plain request to the same model, at about half the cost: [results](docs/features/002-root-cause-agent/results.md).
- Two tests and two bugs have gone through the whole process so far. Both bugs were already public and fixed.
- [Account isolation](https://github.com/AndreyPilipchenko/ai-test-flow-tests/blob/main/specs/SPEC-003-account-isolation/spec.md) has an approved spec and eight test cases, each with an automated test. All pass on v4.20.3 and v4.21.0, so there is no finding about it.
- The way from a failed test to the bug request in Slack was tried once with the real model, on a bug that was known already: [results](docs/features/002-root-cause-agent/results.md#from-a-failed-test-to-slack). The agent also sorted [five made-up failures](docs/features/002-root-cause-agent/results.md#five-failures-with-two-causes) under their two causes, in one run. A failure that nobody knew before has not come up yet.
- Masking finds known secrets and typical secret fields. An unknown secret in an unusual place could be missed. This and other gaps are listed in [technical debt](docs/technical-debt.md).

## Tools

| Area | Tool | State |
|---|---|---|
| UI and API tests | Playwright, TypeScript | Used |
| Agents and checks | Python, LangGraph, Claude Code | Used |
| CI/CD | GitHub Actions | Used |
| Approvals | Slack, GitHub | Used |
| Bugs | Azure DevOps | Used |
| Performance | k6, sitespeed.io | Planned, M5 |
| Stability | Chaos Toolkit | Planned, M6 |

## Milestones

In the order of work:

| Milestone | Result | State |
|---|---|---|
| **M0** | Trials of the risky parts | [Done](docs/decisions/0001-m0-trials.md) |
| **M1a** | One bug through the full loop | Almost done, a few last checks are open |
| **M3** | Knowledge base: agents look up specs, tests, findings and the Chatwoot help center, and always name the source | Built, answers only partly judged |
| **M4** | From a requirement to test cases to a reviewed Playwright test | **In progress**, see below |
| **M1b** | Tests for account isolation, and a nightly run | Tests done, nightly run open |
| **M1c** | A service boundary and production checks. Bot and watcher run in the cloud | Planned |
| **M2** | Measured root cause analysis and guarded test repair | Planned |
| **M5** | Performance checks | Planned |
| **M6** | Stability checks | Planned |
| **M7** | Optional: tests with models of other AI providers, support for Amazon Bedrock and Azure, and further checks | Planned |

**The steps of M4:**

1. Requirement review: built
2. Test case writing: built, but not used for a completely new spec yet ([spec](docs/features/008-test-cases/spec.md), [results](docs/features/008-test-cases/results.md))
3. Test cases kept the same in Git and Azure DevOps
4. Gap analysis: which criteria no test proves
5. Test writing, joined with the steps before
6. An orchestrator that runs the steps and stops at each approval

## Structure

| Folder | Purpose |
|---|---|
| `agent/` | Isolated container for the test writing agent |
| `agents/` | [Root cause agent, watcher, knowledge base and requirement review](agents/README.md), in Python with LangGraph |
| `approvals/` | [Slack bot](approvals/README.md) that shows requests and passes on the owner's answer |
| `aut/chatwoot/` | Setup of the application under test |
| `src/core/` | Code that works for any application |
| `ai-test-flow-tests/` | Your clone of the [test repository](https://github.com/AndreyPilipchenko/ai-test-flow-tests) with the approved requirements, test cases and tests; ignored by Git |
| `policy/` | Risk tiers and agent limits |
| `findings/` | Root cause analysis records |
| `scripts/` | Repository checks |
| `docs/features/` | Spec, plan and tasks of each part of the framework, made with [Spec Kit](docs/decisions/0003-spec-kit.md) |
| `docs/decisions/` | Decision records |
| `docs/technical-debt.md` | Known gaps and planned tests |

## Try it on your computer

Requires Docker, Node.js 24 and Python 3.12 or newer. Everything runs locally, with made-up data.

```sh
git clone https://github.com/AndreyPilipchenko/ai-test-flow.git
cd ai-test-flow
git clone https://github.com/AndreyPilipchenko/ai-test-flow-tests.git
npm ci --ignore-scripts
npm ci --ignore-scripts --prefix ai-test-flow-tests
node ai-test-flow-tests/node_modules/@playwright/test/cli.js install chromium
node aut/chatwoot/init-env.ts               # once: creates .env with random local secrets
node aut/chatwoot/start.ts v4.20.0          # the version with the bug
AUT_VERSION=v4.20.0 npm test                # TC-001 fails: the email shows the private address
node aut/chatwoot/start.ts v4.20.0 --down   # stop it and delete its data
```

In PowerShell, start the tests with `$env:AUT_VERSION = 'v4.20.0'; npm test`.

With `v4.20.3` in all three places, TC-001 passes. To explain a failed run with the root cause agent, see [agents](agents/README.md); it needs a sign-in or key of the AI provider that [agents/config.toml](agents/config.toml) names, by default Claude. The Slack part needs [its own setup](docs/features/004-slack-approvals/quickstart.md).

## Development

The checks of this repository, after the setup above. The Python parts need [uv](https://docs.astral.sh/uv/), which installs their packages:

```sh
npm run test:scripts         # tests of our own checks
python -m unittest discover -s scripts
npm run typecheck
uv run --locked --project agents python -m unittest discover -s agents
uv run --locked --project approvals python -m unittest discover -s approvals
npm run check:local-files    # no local-only file is tracked
npm run check:traceability   # criterion, case, test, finding and bug are linked
```

## Licence

[MIT](LICENSE). See [NOTICE.md](NOTICE.md) for credits.
