# Implementation Plan: Knowledge base with sources

**Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md), approved on 2026-12-28

## Summary

A small program reads the merged files of both repositories, cuts them into passages and puts them into one search file. The model first writes a made-up answer, and question and made-up answer go through word search together. The best passages go to the model in its container, and code checks each source and quote of the answer. In Slack, the bot passes question and answer on, and the watcher does the work, as with `/stats`. A fixed set of questions measures search and answers.

## Technical Context

- **Language**: Python 3.12, LangGraph for the answer steps
- **Search**: SQLite with its built-in word search. **No new package**
- **Storage**: `agent-runs/knowledge/`, ignored by Git: the search file, the help center copy and one folder for each question. It can be deleted; only the metrics are lost
- **Testing**: `unittest` with small made-up repositories, the fake `claude` command and a made-up help center. No key, no cost
- **Runs on**: the owner's computer. The search validation also runs in the pull request checks
- **Tried on 2026-12-28**: 431 passages with 63,000 words were built in 1.6 s. For 12 questions, a fitting document was always among the first five. This was judged by file and not by exact place, so it does not count as a result

## Constitution Check

| Principle | How the design meets it | Result |
|---|---|---|
| **I. A person decides** | Only merged files are used. The owner checks the questions and judges the answers | Pass |
| **II. Evidence before claims** | Each statement needs a source and a quote that code found | Pass |
| **III. Spec first** | Approved before this plan | Pass |
| **IV. Test first** | Every task that writes code starts with a failing test | Pass |
| **V. Smallest change** | No new package, no new program that must run, no database server. Meaning search only if numbers ask for it | Pass |
| **Limits: no tools for the model** | Code searches before the model is called. The model gets text and returns data | Pass |

Checked again after the design: no exception.

## Design

**What is read.** Files of `origin/main` through Git, never the working folder, so drafts and local files cannot get in. A short list in the code says which paths belong to which kind. Left out besides the harness manuals: task lists and checklists of the features, because they say what was planned to be done and crowd out the real answer. Receipts and evidence stay out too.

**Results of tests.** The newest finished run on `main` for each Chatwoot version, read with the watcher's existing code and rights.

**Passages.** Cut at headings, with the path and headings kept as a title. Long sections are cut again between list items, table rows or paragraphs, so that a source points to one requirement and not to a whole chapter. The link names the commit and the line, so it still fits after later changes.

**Secrets.** `scripts/mask-secrets.ts` masks the real secrets of FR-024 in all passages when the knowledge base is built. It uses the masking in `src/core/redact.ts`, so there is no second copy that could drift. The stricter check for evidence also refuses everything that looks like a password field. It was tried first and lost 11 of 467 passages, all harmless; these files are public already. On 2026-12-28, no passage held a real secret.

**Search.** Words of the question without filler words, ranked by SQLite, with more weight for headings. `search` shows the first five.

**Answer.** Four steps in LangGraph: the model writes a made-up answer, code searches with the question and these words, the model answers, code checks. The model returns a list of statements, each with passage number and quote, or an empty list with what is missing. Code compares each quote word for word. Wrong statements go back at most twice, then they are left out. The kind of each source comes from the search file, never from the model. The model gets the first 30 passages, about 12,000 tokens; `passages` in the configuration changes this. T015 compares 10 and 30.

**Why a made-up answer.** Questions often use other words than the files. In a free trial with a small local model, a right place was among the first 30 for all 23 questions, instead of 21 ([research.md](./research.md)). It needs one short call and no package.

**Where it runs.** The container gets a copy of the search file, the question and the configuration, all read-only. The copy is deleted afterwards. The record keeps the question, the places of the passages, the answer, what was refused, time and cost.

**Shared code.** `model.py` and `connections.py` move from `root_cause/` up to `agents/`, because a second agent needs them now, as planned in spec 005. The function that starts the container becomes usable for both. Nothing else changes there.

**Configuration.** A new section `[knowledge]` in `agents/config.toml`: `provider`, `model`, `thinking`, `rounds = 3`, `minutes = 2`, `usd_per_question = 0.5`, `usd_per_day = 20.0`, `passages = 30`. A question whose cost is not known counts with the full 0.50.

**Slack.** The bot writes a question file, and the watcher answers with a message of the new kind `answer`. Questions run one after the other in a thread of their own, so that a long analysis or a question never holds up the other. The bot builds the links only for GitHub files of the two repositories and pages of the help center. The contract is extended where it is: [local-messages.md](../004-slack-approvals/contracts/local-messages.md).

**Help center.** The list of articles names the change date of each one, but mixes all languages (936 on 2026-12-28). The English ones come from the English start page: on 2026-12-28 it named the same 159 articles as all 16 category pages together. Articles are read as plain text, which the site offers. A new copy replaces the old one only when it is complete.

**Validation.** `questions.json` holds the 50 questions, their right places, and which thirteen are held back. A right place is a file and some exact words in it, and the check fails if no passage holds them any more. The owner judges answers on the command line with yes or no. The validation of answers obeys the daily limit and goes on the next day from where it stopped.

**First measurement.** On 2026-12-28, word search found a right place among the first five for 16 of the 23 questions that are not held back: 12 of the first 15, and 4 of the 8 that were added later. Three more were among the first eight. The first target, 36 of 40 among the first five, looked out of reach, so the owner changed it after the research.

**Meaning search.** Tried outside the project first, on the same questions, so that no package comes in before FR-021 is met.

## Project Structure

```text
agents/
├── config.toml, settings.py      new section [knowledge]
├── model.py, connections.py      moved from root_cause/
└── knowledge/
    ├── sources.py                what is read, passages, search file
    ├── search.py                 word search
    ├── help_center.py            sync
    ├── answer.py                 the steps of an answer, runs in the container
    ├── ask.py                    commands of the owner: update, search, ask, metrics
    ├── validate.py               the report of FR-019, and judging
    ├── questions.json            the 50 questions
    └── tests/
agents/root_cause/watch.py        answers questions from Slack
approvals/                        /ask, the answer and its two buttons
.github/workflows/                search validation in the pull request checks
```

No `data-model.md`, `contracts/` or `quickstart.md`: only the Slack files are used by another program, and their contract exists already. How to use it goes into `agents/README.md`.

## Order of pull requests

| PR | Content | What the owner can try |
|---|---|---|
| **1** | This plan, sources, search, first questions | Search on the command line, free |
| **2** | Answers with checked sources, limits, records | Ask on the command line |
| **3** | Slack and metrics | `/ask` in Slack |
| **4** | Help center, all 50 questions, validation, decision about meaning search | The report |

## Risks

| Risk | Answer |
|---|---|
| A quote exists but does not support the statement | Code cannot see this. The owner judges 20 answers, and the button **Wrong** reports it later |
| Questions written by the AI use the same words as the text, so word search looks too good | Written without looking at the text, and checked by the owner. The owner's own questions from Slack are added first |
| The help center changes its pages | The sync stops and keeps the old copy |
| Moving `model.py` breaks the root cause agent | Its tests stay as they are apart from the import, and one example case runs again after the owner agreed |
| Cost of the validation is not known yet | Measured with the first ten questions, then the owner decides about the rest |

**Way back:** revert the pull request. Nothing else depends on the knowledge base before M4.
