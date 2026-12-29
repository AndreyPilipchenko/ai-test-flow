# Implementation Plan: Requirement review

**Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md), approved on 2026-12-28

## Summary

One command reviews a draft. Code picks passages from the knowledge base, the model lists points, and code checks every quote. The owner answers in the terminal, and each answer is saved at once. Then the model suggests changed lines, code drops every line without an answer behind it, and the owner sees the difference before the draft changes.

## Technical Context

- **Language**: Python 3.12, LangGraph for the steps with the model. **No new package**
- **Reused**: the model call, its limits, the run record and the container of the other two agents; the search file and the masking of the knowledge base; the format check in `scripts/traceability.py`
- **Storage**: `agent-runs/requirements/`, ignored by Git: one folder for each review. If it is deleted, only the reviews are lost
- **Testing**: `unittest` with the fake model. No key, no cost
- **Runs on**: the owner's computer
- **Depends on**: the move of the checks to Python (branch `feature/python-checks`). The code of this feature starts after its merge

## Constitution Check

| Principle | How the design meets it | Result |
|---|---|---|
| **I. A person decides** | The owner answers, accepts the wording and approves the spec as before. The command has no access to GitHub | Pass |
| **II. Evidence before claims** | Every point needs a quote that code found. "No points found" is not called complete | Pass |
| **III. Spec first** | Approved before this plan | Pass |
| **IV. Test first** | Every task that writes code starts with a failing test | Pass |
| **V. Smallest change** | One command, no new package, no new program that must run | Pass |
| **Limits: no tools for the model** | Code picks the passages before the model is called. The model gets text and returns data | Pass |

Checked again after the design: no exception.

## Design

**One command.** `review.py <path of spec.md>` starts a review, or continues the last one of this file. For each open point the owner types an answer, `/open`, `/fine` (not a problem), or presses Enter to decide later. The slash is needed because "no" is a normal answer to a question. When no point waits any more, it offers the new wording and says that this draws additional cost. `--new` reviews the present text again. Only a first start, `--new` and new wording cost money.

**What is refused before any cost.** A file without the heading and criteria of our format, a draft with a real secret, a missing knowledge base, a wrong configuration. The format check is taken out of `traceability.py` as one function, so that both use the same rules.

**Which passages the model gets.** All approved requirements, because an overlooked conflict is the worst mistake, and they have only about 3,300 characters today. Then findings and help center articles, found by word search with each criterion and with the requirement text, up to 40 passages in total. Left out:

- the old version of the same spec, because it is what the draft replaces
- test cases, tests and results, because they show what is tested, never what is right
- decisions and other documentation. They describe this framework, not Chatwoot, and hold 446 of 1,862 passages

Tried on 2026-12-28 without AI, on SPEC-001, SPEC-002 and a made-up draft about account isolation: each got 40 passages with 22,000 to 28,000 characters. For the isolation draft, the help center's section about the two built-in roles was among the first six. This shows that fitting text arrives, not that the points will be good.

**Points.** The model returns kind, problem, question and quotes, each with the draft or the number of a passage. Code checks the quotes as in the knowledge base, and that a conflict has two places. Wrong points go back at most twice, then they are left out and counted. A point that the owner called "not a problem" is dropped if it has the same kind and quote again.

**Wording.** The model gets the draft with line numbers and the answers. It returns changes: which lines, the new text, and which answers they come from. Code drops a change without an existing answer. An answer that only confirms the draft changes no line, but goes into "Sources". Code cannot see whether a sentence says more than the answer, so the owner sees each change next to its answer. An answer that contradicts another one or a passage comes back as a new point. Only the approved requirements are given as passages here. If the owner leaves such a point open, the answers it is about are not used.

Code, not the model, adds the lines to "Open questions" and "Sources". For "Sources", the model translates the decision into one English sentence, and code adds the date and the criterion. If every point was left open or is no problem, this step needs no model and is free.

**Accepting.** The result must pass the format check. The draft is written only after `y`, and only if it is still the text that was reviewed. Otherwise the command names the change and offers `--new`. After that the review is closed. A refused suggestion is shown again for free as long as the answers are the same.

**Saving.** One `review.json` holds the draft, the points with their state and quotes, the answers, the suggestion and what was accepted. It is written after each answer, first to a second file and then renamed, so that a crash cannot destroy it.

**Configuration.** A new section `[requirement-review]`: `provider`, `model`, `thinking`, `rounds = 3`, `minutes = 5`, `usd_per_step = 1.0`, `passages = 40`.

**Shared code.** This agent imports the common parts from `root_cause/` and `knowledge/`, as the knowledge base does. Moving them into one shared place is planned as its own step in M4 and is not part of this feature.

**Examples.** Six drafts with the planted problems written down before the first run. They stay out of the knowledge base, like the prompts. For SC-003, an answered or left open point counts as useful, and "not a problem" as not useful.

## Project Structure

```text
agents/
├── config.toml, settings.py, Dockerfile   new section and folder
├── knowledge/sources.py                   keeps the examples out
└── requirement_review/
    ├── review.py                          the owner's command, saving, passages, accepting
    ├── points.py                          finds and checks points, runs in the container
    ├── wording.py                         suggests and checks lines, runs in the container
    ├── lines.py                           changes the text, without a model; used by both
    ├── prompts/
    ├── examples/                          six drafts and expected.json
    └── tests/
scripts/traceability.py                    format check of one spec as a function
```

No `research.md`, `data-model.md`, `contracts/` or `quickstart.md`: nothing had to be researched outside the project, and no other program reads the files. How to use it goes into `agents/README.md`.

## Order of pull requests

| PR | Content | What the owner can try |
|---|---|---|
| **1** | Spec, plan, points, saved answers, examples | Review a draft and answer, then correct it by hand |
| **2** | New wording, results | From a draft to accepted wording |

## Risks

| Risk | Answer |
|---|---|
| Many points that nobody needs | At most 10 are shown. "Not a problem" is counted (SC-003), and the instructions change if there are too many |
| A real gap is not found | The result never says "complete". The examples measure it only roughly |
| A quote exists, but the point is wrong | Code cannot see this. The owner decides about each point |
| Word search misses a conflict with the help center | Approved requirements are always included. The help center only raises questions |
| The approved requirements grow too large | They count towards the 40 passages. When they fill more than half, the command says so, and they need a search as well |
| The Python move changes the same files | Code starts after its merge |

**Way back:** revert the pull request. Nothing depends on this command, and approving a spec works without it.
