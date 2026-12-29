# Tasks: Requirement review

**Input**: [spec.md](./spec.md), [plan.md](./plan.md)

Each task that writes code starts with a failing test. **[P]** means that it can be done at the same time as the others before the next task without a [P]. No code before `feature/python-checks` is merged.

## Phase 1: Preparation (PR 1)

- [x] T001 Bring the merged Python checks into the branch. Then test, and take the format check of one spec out of `check_specs` in scripts/traceability.py as a function; its existing tests stay as they are (FR-012)
- [x] T002 [P] Test, then add the section `[requirement-review]` to agents/settings.py, agents/config.toml and agents/tests/config.toml, and the folder to agents/Dockerfile (FR-015, FR-016)
- [x] T003 [P] Test, then keep agents/requirement_review/examples/ out of the knowledge base in agents/knowledge/sources.py

## Phase 2: Points (PR 1, story 1)

**Goal**: a list of points with real quotes.

- [x] T004 [US1] Write six drafts in agents/requirement_review/examples/, and expected.json with 10 planted problems of all three kinds. One draft must be refused, one holds instructions to the AI. The owner checks them before the first real run (SC-001, SC-002)
- [x] T005 [US1] Test, then choose the passages in agents/requirement_review/review.py: all requirements, own old version left out, no tests or framework documents, no passage twice, at most 40, notice when requirements fill more than half (FR-006)
- [x] T006 [US1] Test, then write agents/requirement_review/points.py and prompts/points.md with the fake model: each kind, wrong quote, wrong place, conflict with one place only, sent back twice and left out, same cause once, more than 10, none, instructions in the draft, cancelled (FR-002 to FR-005, SC-004)
- [x] T007 [US1] Test, then start a review in agents/requirement_review/review.py: refusals before any cost, check for secrets, record, date of the knowledge base, limit reached (FR-001, FR-015 to FR-018)

**Checkpoint**: with the fake model, a draft gives a checked list, and every refusal happens before any cost.

## Phase 3: Answers (PR 1, story 2)

**Goal**: answer now or another day.

- [x] T008 [US2] Test, then answer, `/open`, `/fine`, later, and change an answer in agents/requirement_review/review.py. Saved after each one, also when the program is stopped in between; a secret in an answer is refused (FR-007 to FR-009, FR-017, SC-005)
- [x] T009 [US2] Test, then continue a review: no paid step, changed draft, outdated points, `--new`, and points that are "not a problem" stay away (FR-008)
- [x] T010 [US2] Describe the command, its cost and its records in agents/README.md
- [x] T011 [US1] After the owner agreed to the cost: the six examples with the real Claude, at most $5. Compare with expected.json, and record found, missed, needless points, time and cost in docs/features/007-requirement-review/results.md (SC-001 to SC-004)

**Checkpoint**: the owner reviews one example, stops, and continues after a restart.

## Phase 4: Wording (PR 2, story 3)

**Goal**: answers become lines of the spec.

- [x] T012 [US3] Test, then write agents/requirement_review/wording.py and prompts/wording.md with the fake model: changed and added lines, change without an answer dropped, planted extra line, overlapping changes, contradicting answers become a new point, cancelled (FR-010, SC-006)
- [x] T013 [US3] Test, then add the lines for "Open questions" and "Sources" by code, with date and criterion, also when a section is missing or says "None." (FR-011)
- [x] T014 [US3] Test, then show and accept the difference in agents/requirement_review/review.py: each change next to its answer, format check, `y` and `n`, draft changed in between, line endings kept (FR-010, FR-012, FR-013)
- [x] T015 [US3] Test that no part of agents/requirement_review/ can commit, push or reach GitHub, Slack or Azure DevOps (FR-014)

## Phase 5: Proof (PR 2)

- [x] T016 [US3] After the owner agreed to the cost: wording for the five examples with prepared answers, at most $5. Add the result to results.md (SC-006)
- [x] T017 The owner reviews the first real draft, from the review to the approved spec, and says whether it was worth time and cost. Record in results.md (SC-003, SC-007)
- [x] T018 Update README.md, agents/README.md and docs/technical-debt.md with what was measured and what was not
- [x] T019 Run `/speckit-converge` and record its result here. Done on 2026-12-29: no gap found

## Order

T001 to T003 first. T004 needs nothing and may start before the merge of the Python move, because it writes no code. T005 to T009 in this order, T011 after T004 and T009. T012 before T013 and T014.

T017 waits for a new requirement from the owner. If there is none yet, PR 2 is merged with T017 open.
