# Implementation Plan: Test case writing

**Date**: 2026-12-29 | **Spec**: [spec.md](./spec.md), approved on 2026-12-29

## Summary

One command writes the cases for a spec. On the owner's computer, code picks passages, makes a checkout and lists the API addresses. In the container, code starts the writer, runs the harness's check, starts a reviewer and sends problems back. The owner reads the draft, changes single cases, and accepts. Rules, format and check live in the harness.

## Technical Context

- **Language**: Python 3.12 with LangGraph for the steps, as in the other agents. The harness's command is JavaScript on Node, like the rest of the harness. **No new package**
- **Reused**: container, proxy, run record, limits and settings; the choice of passages, the secret check and the questions to the owner from the requirement review; the format check in `scripts/traceability.py`
- **Storage**: `agent-runs/test-cases/`, ignored by Git
- **Testing**: `unittest` with the fake model, and the harness's own tests. No key, no cost
- **Runs on**: the owner's computer, with Docker

## Constitution Check

| Principle | How the design meets it | Result |
|---|---|---|
| **I. A person decides** | Nothing is written before the owner's yes. No access to GitHub | Pass |
| **II. Evidence before claims** | Each criterion shows its proof. Open objections are shown | Pass |
| **III. Spec first** | Approved before this plan | Pass |
| **IV. Test first** | Every task that writes code starts with a failing test | Pass |
| **V. Smallest change** | One command, no new package | Pass |
| **Limits: no tools for the model** | The AI may read its checkout | **Exception**, approved with the spec |

The exception goes into `CLAUDE.md`, the constitution and decision 0004, for this one agent. Checked again after the design: no other exception.

## What was tried first

**Can the AI read its own sign-in?** Tried on 2026-12-29 without cost: a fake AI service in a container without network told Claude Code 2.1.358 which files to read.

| Asked for | With `--allowedTools Read`, as in the trial | Without it |
|---|---|---|
| A file in the checkout | Read | Read |
| A planted file next to the sign-in | **Read** | Refused |
| A file outside, also with `..` or through a link in the checkout | **Read** | Refused |
| Search and file list outside | **Answered** | Refused |
| Write a file, run a command | No such tool | No such tool |

So the agent offers `Read`, `Glob` and `Grep`, uses the mode `dontAsk`, and allows nothing beyond that. In the trial itself, the AI read only the checkout.

**Can the API addresses be listed without starting Chatwoot?** Yes. The image of v4.20.3 lists them in 12 seconds, without network and without a database.

## Design

**One command.** `write.py <path of spec.md>` writes a draft, or continues the last one of this file. `--new` starts again. Only a first start, `--new` and a change cost money.

**What is refused before any cost.** A spec in the wrong format or with a real secret, a missing knowledge base, a provider other than Claude Code, and a spec whose criteria all have cases already.

**The checkout.** `git archive` of `origin/main` of the test repository, plus the owner's spec and the existing cases of this spec. It has no Git history. The container gets it read-only. The command fetches first, and says so if it cannot.

**API addresses.** Code asks the image of the tested version, v4.20.3, and keeps the list for each image. It lies in the checkout, so the AI can search it. Code finds every `/api/...` in a case, and compares method and path; a placeholder such as `<id>` fits any ID. An address without a method is compared by path only.

**Passages.** The choice of the requirement review, with more kinds: all other approved specs, then findings, results, the help center, decisions and documentation, up to 40 in total.

**Writing.** The instructions are our own short text plus the harness's skill, which code reads from the checkout. The model returns cases, proofs, questions and used passages as data. Steps:

1. The writer returns the draft.
2. Code runs the harness's `check` and compares addresses and passages. Problems go back to the writer.
3. If nothing is wrong, a new reviewer looks for gaps. Objections go back to the writer, who may keep a case if the spec does not support the objection.
4. After two returns it ends. A last version with a wrong form is not used, but the last correct one is. If there is none, the run ends without a draft.

The draft notes whether its last version was reviewed. Objections that are still open come first in the overview.

**The owner's view.** The command prints questions and objections, then for each criterion its text, proof and fault, then the passages. The full cases are a rendered table in `draft.md`, next to the record.

**One change.** The owner types the number of a case and the wish. The model gets the spec, the draft, the passages and the checkout, and returns this one case with its proofs, or says why the spec has to change first. Code puts the case into the draft, so it cannot change another one. The same checks follow, then a new reviewer, who gets the wish as well and looks only at this case and its criteria. The case goes back at most once, because of a check or an objection. So a change needs at most three calls. What is still open is shown next to the difference. If a limit ends the run before the review, the changed case is kept and marked as not reviewed. After the difference, the owner keeps the change or takes it back.

**Accepting.** `y` writes `test-cases.md`: existing text stays exactly as it is, new cases follow. Code checks before that spec and file are unchanged, that the numbers are still free, and that the format check accepts the result. A criterion with only a question does not stop this, but the owner is told that the checks refuse the pull request until it has a case. `--new` then covers only what is missing.

**Saving.** One `draft.json`, written after each step as in the requirement review.

**Configuration.** A new section `[test-cases]`: `provider`, `model`, `thinking`, `rounds = 3`, `minutes = 15`, `usd_per_draft = 4.0`, `minutes_per_change = 5`, `usd_per_change = 1.5`, `passages = 40`.

**The harness.** One new file, `scripts/cases.mjs`, that needs only Node:

- `cases check <spec.md>` checks the cases next to a spec
- `cases check <spec.md> <draft.json>` checks a draft that is not written yet
- `cases write <spec.md> <draft.json>` prints the finished file. It writes nothing itself, so the caller decides

The case design skill becomes short and uses these commands. It asks a person if there is one, and otherwise writes a question. The form of `draft.json` is described once, in the harness's `docs/test-case-design.md`. The old code stays, because five other files use it.

**Measuring.** `--measure` leaves out the approved cases of this spec, and every passage that names it. This matters: spec 008 itself mentions a proof for SPEC-003. A draft made this way cannot be accepted.

## Project Structure

```text
agents/
├── connections.py                 may offer reading in one folder
├── config.toml, settings.py, Dockerfile   new section and folder
├── requirement_review/review.py   shares passages and container start
└── test_cases/
    ├── write.py                   the owner's command, checkout, view, accepting
    ├── draft.py                   writer, checks and reviewer, runs in the container
    ├── change.py                  one changed case, runs in the container
    ├── addresses.py               lists and compares API addresses
    ├── check_reading.py           the try above, to repeat before each update of Claude Code
    ├── prompts/
    ├── examples/                  one made-up spec, faults.md
    └── tests/

ai-test-flow-tests/harness/
├── scripts/cases.mjs              check and write
├── scripts/cli.mjs                knows the new command
├── scripts/hooks/guard.mjs        corrected start message
├── .agents/skills/test-case-design/SKILL.md
├── docs/test-case-design.md, OUR-CHANGES.md
└── harness-tests/cases.test.mjs
```

No `research.md`, `data-model.md`, `contracts/` or `quickstart.md`: what was tried is above, the one form that two programs share is described in the harness, and how to use the command goes into `agents/README.md`.

## Order of pull requests

| PR | Repository | Content | What the owner can try |
|---|---|---|---|
| **1** | `ai-test-flow-tests` | Harness: skill, `cases`, start message | Check the cases of SPEC-001 to SPEC-003 |
| **2** | `ai-test-flow` | Spec, plan, writing with reviews, view | Get a draft and copy it by hand |
| **3** | `ai-test-flow` | Changes, accepting, results | From spec to accepted cases |

## Risks

| Risk | Answer |
|---|---|
| Only a rule inside Claude Code keeps the AI from its sign-in | The version is pinned, and `check_reading.py` is repeated before each update. The container reaches only the provider's sites, so a leak could not be sent elsewhere. It could still stand in a draft, which the owner reads |
| The cases look complete, but miss a fault | Ten faults are written down before the first run (SC-001). The overview names one fault for each criterion, so the owner can judge it |
| The passages take the AI away from the spec | Expected results come only from the spec. The reviewer looks for steps that go beyond it |
| The writer gives in to a wrong objection | It may refuse, and the objection is then shown to the owner |
| The checked addresses are those of v4.20.3, but the owner counts the latest version as correct | v4.21.0 joins our setup in a pull request that is needed anyway. Then one constant changes |
| The harness changes break test writing | Its own tests run before and after, and the differences are explained |

**Way back:** revert the pull requests. Cases can still be written by hand, as before.
