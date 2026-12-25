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
├── messages.py                     preview → plain Slack text; no network
├── bot.py                          Slack connection, user check
└── tests/
scripts/publish-bug.ts              drafts from a bot branch, the bot's approval, bug by tag
scripts/collect_records.py          one pull request for finished findings
.github/workflows/publish.yml       saves the preview, fetches the draft apart from the code
agent/open-pr.sh                    can push a draft without a pull request

ai-test-flow-tests/
└── .github/workflows/approve-spec.yml
```

The checks for `approve-spec.yml` live in `scripts/` of the main repository, next to `check_case_changes.py`, and are loaded from its `main`.

## Three apps, three small jobs

| App | May | May not |
|---|---|---|
| **Agent bot** (exists) | Push bot branches, open pull requests | Approve, merge |
| **Approval bot** (new) | Read runs, answer waiting steps, in both repositories | Change content, merge, start workflows |
| **Spec merger** (new) | Merge pull requests in the test repository | Anything in the main repository. Its key exists only in the approved workflow |

The spec merger's right is wider than its job: GitHub cannot limit it to `specs/`. The workflow does that, and the key is not available anywhere else.

## Trial before the code

Three questions that the documentation leaves open. The trial uses a branch in the test repository with its own environment, and is deleted afterwards.

| # | Question | If the answer is no |
|---|---|---|
| **1** | Can our own app release a waiting step in a personal, public repository? | Slack links to GitHub's button |
| **2** | Can the workflow read who approved, with the comment that holds the fingerprint? | Look for another record on GitHub. Without one, as in 1 |
| **3** | Can the spec merger pass the review rule, but only through a pull request? | User Story 2 is dropped |

I report the results and stop before writing code if any answer is no.

## Order of pull requests

| # | Repository | Content | Tier |
|---|---|---|---|
| **1** | main | This spec, plan and tasks | T3, because of `CLAUDE.md` and the constitution |
| **2** | main | Results of the trial, bot, Publish bug, records command, spec checks | T3 |
| **3** | tests | `approve-spec.yml` | T3 |

## Risks

| Risk | Answer |
|---|---|
| Someone takes over the Slack account | Two-factor sign-in for Slack. The attacker can only answer requests that the owner started |
| Someone gets the bot's key | The same limit: it answers waiting steps and cannot create content. The workflow still checks everything else |
| GitHub changes the preview feature | The gate check stops every write. The owner switches back to GitHub's button |
| The draft tries to attack the workflow | Read as data, refused if it contains anything but ordinary files, size limited |
| Slack keeps the messages | They hold nothing that is not already public in the draft or pull request |

## Complexity Tracking

| Exception | Why needed | Simpler alternative rejected because |
|---|---|---|
| Changes in `scripts/publish-bug.ts` stay in TypeScript | 384 tested lines that write to Azure DevOps | A rewrite would risk a proven write path for a small change |
