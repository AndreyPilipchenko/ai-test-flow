# Tasks: Root cause agent

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: required, and seen to fail first (constitution IV).

**Format**: `[ID] [P?] [Story?] Description`. [P] means it can be done in parallel. "PR 1" to "PR 4" are the pull requests in plan.md. Automated tests use a fake model: they are free and need no sign-in.

## Phase 1: Setup

- [x] T001 (PR 2) Create `agents/pyproject.toml` and `agents/uv.lock` with the versions from plan.md
- [x] T002 [P] (PR 2) Ignore `agent-runs/` and Python's local folders, and allow logs under `findings/`, in `.gitignore`
- [x] T003 [P] (PR 2) Run the agent's tests in `.github/workflows/pr.yml`, with uv pinned

## Phase 2: Foundation

**Purpose**: what must hold before any text reaches the model. Needed by every story.

- [x] T004 [P] (PR 2) Test in `scripts/check-evidence.test.ts`, then write `scripts/check-evidence.ts`: stops for a known secret and for a line that masking would change, prints only the file name (FR-003)
- [x] T005 [P] (PR 2) Test in `agents/root_cause/tests/test_model.py`, then write `agents/root_cause/model.py` after `contracts/model-call.md`: stops when another tool or an MCP server is offered, adds up the cost of failed calls too, ends the process at the time limit (FR-018, FR-019)
- [x] T006 (PR 2) Try the call with a real sign-in: a full request with real evidence, its cost, and whether the spending limit stops it. Record the result in `docs/features/002-root-cause-agent/research.md`. If a request costs so much that three rounds don't fit into 2 dollars, stop and ask the owner

**Checkpoint**: a planted secret stops the start; the cost of one real request is known.

## Phase 3: User Story 1 - An explained cause (P1)

**Goal**: a draft finding with checked quotes, or "unknown".

**Independent test**: quickstart rows 1 to 5 and 7 to 9.

- [x] T007 [US1] (PR 2) Test in `agents/root_cause/tests/test_evidence.py`, then write `agents/root_cause/evidence.py`: refuse a passed or absent case, select in the order of `data-model.md` "Selected evidence", search, count what was not read, find quotes also in their escaped form (FR-002, 004, 007, 014)
- [x] T008 [US1] (PR 2) Test in `agents/root_cause/tests/test_rules.py`, then write the rules of `data-model.md` "Rules checked by code" in `agents/root_cause/rules.py`, including `Cause.route`, `Cause.evidence` and `Review.disproved` as defined there (FR-005, 006, 007, 011)
- [x] T009 [US1] (PR 2) Write the instructions `agents/root_cause/prompts/propose.md` and `disprove.md`. Evidence stands between marks with a random number, as in `contracts/model-call.md`
- [x] T010 [US1] (PR 2) Test in `agents/root_cause/tests/test_graph.py`, then write `agents/root_cause/graph.py`: at most three rounds, the review doesn't see the first answer's reasoning, "unknown" and "cancelled" as in `data-model.md` "Steps and results" (FR-008, 009, 019)
- [x] T011 [US1] (PR 2) Test in `agents/root_cause/tests/test_draft.py`, then write `finding.json` and the run record in `agents/root_cause/draft.py`. The record is written after each step, so it survives a failure (FR-014, 020)
- [x] T012 [US1] (PR 2) Create `agents/Dockerfile`, `agents/compose.yaml` and `agents/squid.conf` after `contracts/command.md` "The container", and see from inside that GitHub, Azure DevOps and `.env` can't be reached (FR-021)
- [x] T013 [US1] (PR 2) Test in `agents/root_cause/tests/test_start.py`, then write `agents/root_cause/start.py` after `contracts/command.md`: order, exit codes, `--plain`, no overwriting, copies only a draft that passes `scripts/check-finding.ts` (FR-001, 012, 015, 016, 017)

**Checkpoint**: the failed run of TC-001 alone gives a draft with a probable cause.

## Phase 4: User Story 2 - Proof from a second run (P2)

**Goal**: "confirmed" only when the second run proves it.

**Independent test**: quickstart rows 6 and 11.

- [x] T014 [US2] (PR 2) Test in `agents/root_cause/tests/test_rules.py` each row of `data-model.md` "What a second run proves", and each with one condition broken. Then write it in `agents/root_cause/rules.py` (FR-010)
- [x] T015 [US2] (PR 2) Test in `agents/root_cause/tests/test_draft.py`, then add the proof quote, or the reason for "probable", and `evidence/second/` in `agents/root_cause/draft.py`

**Checkpoint**: both runs of TC-001 together give a confirmed cause.

## Phase 5: User Story 3 - Bug text (P3)

**Goal**: a bug text that the approval process accepts.

**Independent test**: quickstart row 13.

- [x] T016 [US3] (PR 2) Test in `agents/root_cause/tests/test_draft.py`, then write `bug.md` from checked fields in `agents/root_cause/draft.py`: only for a product defect, with "probable" or "confirmed" (FR-013)

**Checkpoint**: `scripts/check-finding.ts` accepts the draft.

## Phase 6: Results and finish

- [x] T017 (PR 2) Describe use and limits in `agents/README.md`, with the risk and rollback note in the pull request
- [x] T018 (PR 3) Prepare the five example cases of SC-001. Write down the expected answers outside this repository before the first run, where the agent can't read them
- [x] T019 (PR 3) Run the five cases, and each with `--plain` (quickstart row 10). Publish both results with cost, time and the expected answers in `docs/features/002-root-cause-agent/results.md`, whichever is better (SC-001 to SC-005, SC-007)
- [x] T020 (PR 4) The owner starts the agent with both runs of TC-001, reviews `findings/F-001/` and measures the time from a cause to its line (SC-006). Then the owner starts the bot command that opens the pull request. Result, 2026-12-25: under one minute, with the readable page `finding.md`
- [x] T021 Run `/speckit-converge` and mark this list. Result, 2026-12-25: no gap in the code. T020 was finished after it

## Phase 7: Automatic start, several failures, statistics (added on 2026-12-26)

After the Slack bot of spec 004 works. Tests first, with the fake model.

- [x] T022 [US6] Test, then remove `flaky` from rules.py, prompts/propose.md and scripts/check-finding.ts, mark intermittent findings, and add prompts/intermittent.md (FR-005, FR-034 to FR-036)
- [x] T023 [US5] Test, then write group.py with prompts/group.md and prompts/same-cause.md: one cause for five tests, two causes mixed, an invented quote, a quote of another test, "unknown" as cause, limit reached (FR-026, FR-028 to FR-031)
- [x] T024 [US5] Test, then add `alsoCases` to draft.py, readable.py, scripts/check-finding.ts and scripts/traceability.ts, and let scripts/publish-bug.ts require every test of the finding in the retest (FR-032, FR-033)
- [x] T031 [US5] **First, high priority.** Test, then let scripts/publish-bug.ts warn in a request to close a bug when another test of the retest did not pass: failed, timeout, no result, known with the same error, known with another error or version; refused if the application was not healthy (FR-044)
- [x] T025 [US6] Test, then write `task.md` in draft.py, and add the action "task" to scripts/publish-bug.ts and publish.yml (FR-038, FR-039)
- [x] T026 [US4] Test, then write watch.py: every row of FR-024, a run seen twice, a restart, a changed error, number of the next finding (FR-001, FR-022 to FR-027, FR-037)
- [x] T027 [US7] Test, then write stats.py against stored records, and add searches and group results to the run record (FR-040 to FR-043, SC-011)
- [x] T028 Real model: run 51853929575, where TC-001 and TC-002 failed on v4.20.0. TC-001 must be recognised as F-001. Write down the expected answer for TC-002 before, outside the repository. Done 2026-12-27 with F-002 hidden, see results.md
- [ ] T029 Real model: five failures with two causes, made for this purpose, grouping written down before (SC-009)
- [ ] T030 Trials of SC-008 and SC-010, then update results.md and agents/README.md

## Dependencies

- T001 before everything in `agents/`; T004, T005 and T012 before T006; T006 before T007 to T013, because its cost may change the limits
- T007, T008, T009 before T010; T010 and T011 before T013
- Stories 2 and 3 need story 1. T014 before T015
- PR 3 needs PR 2 merged. PR 4 can follow without PR 3. T045 of spec 003 needs PR 4

**In parallel**: T002 and T003; T004 and T005. Phases 3 to 5 touch the same files, so they run in order.

**First useful version**: story 1. All three stories still share one pull request, because the finding check rejects a product defect without its bug text.
