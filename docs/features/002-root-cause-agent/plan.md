# Implementation Plan: Root cause agent

**Date**: 2026-12-25 | **Spec**: [spec.md](./spec.md) | **Decision**: [0004](../../decisions/0004-python-agents.md)

## Summary

The owner starts the agent on the downloaded evidence of one failed test. A LangGraph program asks the model for causes, checks every quote itself, and lets a second, fresh request try to disprove the leading cause. After at most three rounds it writes a draft finding for review. The model receives text and returns data. It has no tools.

```text
owner starts ─► check for secrets ─► select evidence ─► propose causes ─► check quotes and rules
                     │ found: stop                            ▲                    │
                                                              │ up to 3 rounds     ▼
                                                              └────────── try to disprove
                                                                                   │
              draft in findings/ ◄─ finding check ◄─ write ◄─ passed, or "unknown" ┘
```

## Technical Context

**Language/Version**: Python 3.12 for the agent

**Primary Dependencies**: LangGraph 1.3.6 and its Pydantic, locked with uv 0.14.0; Claude Code 2.1.358 for the model call

**Storage**: files. Drafts in `findings/`; run records in `agent-runs/`, ignored by Git

**Testing**: `unittest` with a fake model, so tests are free and need no sign-in; five example cases with the real model

**Target Platform**: a container on the owner's computer

**Project Type**: command-line tool

**Constraints**: 15 minutes and 2 US dollars per run; at most 3 rounds; at most 60,000 characters of evidence in the first request

**Scale/Scope**: one test case, one or two runs. The first real evidence has 229 KB per run

## Change of 2026-12-26: automatic start and several failures

```text
failed run ─► watcher: table of FR-024, no AI ─► alert, or "known: F-001", or question to the owner
                     │ 1 to 3 new failures, or the owner agreed
                     ▼
              overview ─► test 1: full analysis as today ─► test 2: same cause? ─► yes, quote checked: add, skip
                                                                    └─ no or in doubt: full analysis
```

| File in `agents/root_cause/` | Job |
|---|---|
| `watch.py` (new) | Finds failed runs, downloads evidence, applies FR-024, starts the container, exchanges files with the Slack bot |
| `group.py`, `prompts/group.md`, `prompts/same-cause.md` (new) | Overview, order, same cause. Each full analysis is the existing `analyse` |
| `prompts/intermittent.md` (new) | Added to the instructions when a failed and a passed run differ in nothing |
| `rules.py` | Without `flaky`; checks the quote of a "same cause" claim |
| `draft.py`, `readable.py` | `alsoCases`, `intermittent`, `task.md` |
| `stats.py` (new) | Calculates statistics from `run.jsonl` |

- **Watcher and Slack bot are two programs.** They exchange files in one ignored folder, `agent-runs/inbox/`. The watcher has no Slack key; the bot has no Claude sign-in and no access to Docker.
- **The model still gets no tools.** The watcher starts the agent; the model starts nothing.
- **LangGraph's own trace is not used.** The run record already holds the steps, and also cost and tokens. LangSmith would send the analysis to another service (FR-021).
- **`flaky` is removed** from `rules.py`, `prompts/propose.md` and `scripts/check-finding.ts`. No finding uses it.

## Constitution Check

| Principle | How the design meets it | Result |
|---|---|---|
| **I. A person decides** | The owner starts each run and reviews an uncommitted draft. The container has no GitHub or Azure DevOps access | Pass |
| **II. Evidence before claims** | Code checks quotes. Code, not the model, decides whether a second run proves the cause | Pass |
| **III. Spec first** | The spec is merged; this plan is reviewed before code | Pass |
| **IV. Test first** | Every rule in `data-model.md` gets a failing test first | Pass |
| **V. Smallest change** | No shared base for later agents, no saved state, no search index. The existing finding check is reused | Pass |
| **Limits: Python for new checks** | One small TypeScript script, see "Complexity Tracking" | Exception |
| **Limits: no tools for the model** | Tried: the call offers only the answer format | Pass |

Checked again after the design: one exception.

## Project Structure

### Documentation (this feature)

```text
docs/features/002-root-cause-agent/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md, results.md
├── checklists/requirements.md
└── contracts/command.md, model-call.md
```

### Source Code

```text
agents/
├── pyproject.toml, uv.lock       pinned dependencies
├── Dockerfile, compose.yaml      own small container, and a proxy that allows only the model's sites
├── squid.conf
└── root_cause/
    ├── start.py                  runs on the owner's computer: checks, starts the container, offers the draft
    ├── graph.py                  steps, rounds and limits
    ├── evidence.py               reads, selects and searches evidence; checks quotes
    ├── rules.py                  what may be claimed, and what a second run proves
    ├── model.py                  the only file that knows how the model is called
    ├── draft.py                  finding.json, bug.md and the run record
    ├── prompts/                  instructions: propose, disprove, intermittent
    └── tests/
scripts/check-evidence.ts         looks for secrets again, with the existing masking code
.github/workflows/pr.yml          runs the agent's tests
.gitignore                        ignores agent-runs/, and allows the logs in findings/, which *.log hides today
```

**Structure Decision**: one folder per agent. Shared code is extracted when a second agent exists, not before.

## Who decides what

| Question | Decided by |
|---|---|
| Which explanations are possible | Model |
| Does the quote exist? | Code |
| Does the leading cause survive the review? | A second model request, which sees the claim and evidence but not the first one's reasoning |
| "Confirmed" or "probable" | Code, from what differs between the two runs |
| Is a product defect allowed at all? | Code: test outcome and state of the application |
| Is the finding right? | The owner, in the pull request |

## Order of pull requests

| # | Repository | Author | Content | Tier |
|---|---|---|---|---|
| **1** | main | Owner | This plan and its tasks | T0 |
| **2** | main | Owner | The agent with tests, container and checks | T3 |
| **3** | main | Owner | Results of the five example cases and the plain request, whichever is better | T0 |
| **4** | main | Bot, started by the owner | Finding F-001 for bug #10824 | T1 |

After number 4, the open trial of bug approval (T045 in spec 003) can use a real finding.

## Risks

| Risk | Answer |
|---|---|
| Chatwoot issue #10824 is public, so the model may know it | Stated with the results. The other four cases are our own |
| Evidence may hold an unknown secret | The masking rules run a second time and must change nothing. The remaining gap is TD-001 |
| The sign-in in the container expires | The run ends as cancelled with that reason. The owner signs in again |
| The limits are too tight | The run is cancelled, never cut short silently. The owner decides on new values |

## Complexity Tracking

| Exception | Why needed | Simpler alternative rejected because |
|---|---|---|
| `scripts/check-evidence.ts` in TypeScript | It uses the masking in `src/core/redact.ts`, which Playwright's reporter also loads | A Python copy of the masking could drift from the original and miss a secret |
