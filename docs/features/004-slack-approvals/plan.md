# Implementation Plan: Approvals in Slack

**Date**: 2026-12-26 | **Spec**: [spec.md](./spec.md) | **Decision**: [0007](../../decisions/0007-approvals-outside-git.md) | **Contract**: [approval.md](./contracts/approval.md)

## Summary

A workflow stops at a GitHub environment, as Publish bug does today. A small bot on the owner's computer finds it, shows its preview in Slack and passes the owner's answer to GitHub. The workflow then checks the fingerprint again and does the work.

```text
owner starts workflow ─► preview job: check, save preview file ─► environment waits
                                                                      │
        Slack ◄── message with full text ◄── bot looks for waiting steps
          │
          └─ Approve ─► bot checks the user ─► GitHub records the approval and fingerprint
                                                                      │
                        write job, code from main: gate ok? same fingerprint? ─► one change
```

GitHub keeps the state. The bot has no database, so a restart loses nothing, and the later website can use the same waiting steps.

## Technical Context

**Language/Version**: Python 3.12 for the bot and new checks; the existing TypeScript for `publish-bug.ts`

**Primary Dependencies**: `slack-bolt` for Slack, and a library to sign GitHub App requests. Both are pinned with uv when the code is written

**Storage**: none. Waiting steps and decisions are on GitHub

**Testing**: `unittest` with stand-ins for Slack and GitHub, then trials on GitHub and in Slack

**Target Platform**: a container on the owner's computer that opens no port

**Constraints**: a text part in Slack has at most 3,000 characters, and a message at most 50 parts. A comment with a decision is kept below 1,000 characters

**Scale/Scope**: one owner, two repositories, a few decisions a day

## Change of 2026-12-26: messages about failed runs

```text
failed run ─► watcher (spec 002) ─► file in agent-runs/inbox/ ─► bot ─► Slack
                    ▲                                                    │
                    └──────────── answer file ◄── bot ◄── button ────────┘
                    │
                    └─ Continue ─► agent bot pushes the draft, starts Publish bug on main ─► waits, as above

failed run ─► rerun.yml waits by itself ─► Rerun ─► bot answers GitHub ─► same version, same commit
```

- **Two kinds of buttons.** Approve, Reject and Rerun answer a waiting step on GitHub. Investigate, Continue and Keep private only write an answer file for the watcher. Format: [local-messages.md](./contracts/local-messages.md).
- **No new right to start workflows.** With `actions: write` a key could also delete runs. After Continue, the agent bot sends a `repository_dispatch` event instead. It needs only `contents: write`, which this bot already has, and always runs the workflow file of `main`. Reruns are started by GitHub (`workflow_run`) and then wait.
- **The agent bot gets one more right:** `actions: read`, so that the watcher can find runs and download their evidence.
- **One queue per finding.** Publish bug has one queue for all requests today, and GitHub cancels all but the newest waiting run in a queue. Several findings of one run would cancel each other. The tag search already prevents two bugs for one finding.
- **`/stats`** goes the same way: the bot writes the question, the watcher runs `stats.py` and writes the answer. The bot never sees the stored requests of the agent.

## Change of 2026-12-26: readable messages and Request changes

- **Folded parts** use Slack's `container` block, which can be closed at first. Tried in Slack with the texts of F-001 and SPEC-002.
- **Structured preview.** The first version sent causes, quotes and doubts as one long text, so nothing in it could be linked or folded. The workflow now sends sections with an address for every quote.
- **Request changes** opens a window in Slack (`views.open`), which needs no further right. This is the only part that has not been tried; the first task does that.

```text
Request changes ─► window: Change the text / Analyse again + note
        └─► bot rejects the waiting request on GitHub ─► answer file ─► watcher ─► agent
                                                                                     │
        Slack ◄── new analysis: note, what changed ◄── same checks as before ◄───────┘
```

- **The bot still has no AI.** It only passes on the note. The agent gets it marked as a hint of the owner, apart from the evidence.
- **Until the watcher exists**, the button is not shown, because nobody could act on the note.

## Constitution Check

| Principle | How the design meets it | Result |
|---|---|---|
| **I. A person decides** | The owner still approves every spec, merge and outside action. The wording changes, because an app carries out the merge of an approved spec | Changed in this pull request |
| **II. Evidence before claims** | A trial answers the open questions before code is written | Pass |
| **III. Spec first** | No code before this pull request is merged | Pass |
| **IV. Test first** | Every refusal in the spec gets a failing test first | Pass |
| **V. Smallest change** | No database, server or website. Fingerprint, evidence comparison and tag search are reused | Pass |
| **Limits: Python for new checks** | Small changes stay in the existing `publish-bug.ts`, instead of a rewrite | Exception |

## Project Structure

```text
approvals/                          the bot; not in agents/, because it uses no AI
├── pyproject.toml, uv.lock
├── Dockerfile, compose.yaml        no port, limits as in agents/compose.yaml
├── github.py                       waiting steps, previews, answers
├── messages.py                     preview or local message → plain Slack text; no network
├── texts.py                        every English text of the bot
├── inbox.py                        reads the watcher's files, writes answers
├── bot.py                          Slack connection, user check
└── tests/
scripts/publish-bug.ts              drafts from a bot branch, the bot's approval, bug by tag
scripts/collect_records.py          one pull request for finished findings
scripts/approval_gate.py            the three checks of the contract, for approve-spec.yml and rerun.yml
scripts/rerun_approval.py           preview and check of a rerun, for rerun.yml
.github/workflows/publish.yml       saves the preview, fetches the draft apart from the code
agent/open-pr.sh                    can push a draft without a pull request
agent/as-bot.ts                     keeps the new keys away from the container

ai-test-flow-tests/
└── .github/workflows/approve-spec.yml, rerun.yml
```

The checks for both workflows live in `scripts/` of the main repository, next to `check_case_changes.py`, and are loaded from its `main`.

## Three apps, three small jobs

| App | May | May not |
|---|---|---|
| **Agent bot** (exists) | Push bot branches, open pull requests, ask for an approval, read runs | Approve, merge |
| **Approval bot** (new) | Read runs, answer waiting steps, in both repositories | Change content, merge, start workflows |
| **Spec merger** (new) | Merge pull requests in the test repository | Anything in the main repository. Its key exists only in the approved workflow |

The spec merger's right is wider than its job: GitHub cannot limit it to `specs/`. The workflow does that, and the key is not available anywhere else.

## Trial before the code

Five questions that the documentation leaves open or that we have not seen work. The trial needs a temporary workflow on `main` of the test repository, because GitHub starts `workflow_run` and `repository_dispatch` only from there. It has its own environment, and both are removed afterwards. The steps are in [quickstart.md](./quickstart.md).

| # | Question | If the answer is no |
|---|---|---|
| **1** | Can our own app release a waiting step in a personal, public repository? | Slack links to GitHub's button |
| **2** | Can the workflow read who approved, with the comment that holds the fingerprint? | Look for another record on GitHub. Without one, as in 1 |
| **3** | Can the spec merger pass the review rule, but only through a pull request? | User Story 2 is dropped |
| **4** | Can a workflow wait for a button after a failed run, without changing that run? | The message links to GitHub, where the owner starts the run again |
| **5** | Can the agent bot start a waiting request with the rights it has? | After Continue, the message links to GitHub, where the owner starts the request |

I report the results and stop before writing code if any answer is no.

## Order of pull requests

| # | Repository | Content | Tier |
|---|---|---|---|
| **1** | main | This spec, plan and tasks | T3, because of `CLAUDE.md` and the constitution |
| **2** | main | Results of the trial, bot, Publish bug, records command, spec checks | T3 |
| **3** | tests | `approve-spec.yml` | T3 |
| **4** | main | Messages about failed runs, `/stats` and Request changes, together with phase 7 of spec 002 | T3 |
| **5** | tests | `rerun.yml` | T3 |

The temporary trial workflow needs two small pull requests in the test repository: one to add it, and one to remove it.

## Risks

| Risk | Answer |
|---|---|
| Someone takes over the Slack account | Two-factor sign-in for Slack. The attacker can answer waiting requests and the watcher's questions, but cannot write their text |
| Someone gets the bot's key | The same limit: it answers waiting steps and cannot create content. The workflow still checks everything else |
| GitHub changes the preview feature | The gate check stops every write. The owner switches back to GitHub's button |
| The draft tries to attack the workflow | Read as data, refused if it contains anything but ordinary files, size limited |
| Slack keeps the messages | They hold only redacted text. An analysis is shown before it is public, so the channel is private and has only the owner and the bot |
| Someone changes the files between watcher and bot | They need access to the owner's computer. The result can be a wrong message or a published draft, never an approval on GitHub |

## Complexity Tracking

| Exception | Why needed | Simpler alternative rejected because |
|---|---|---|
| Changes in `scripts/publish-bug.ts` stay in TypeScript | 384 tested lines that write to Azure DevOps | A rewrite would risk a proven write path for a small change |
