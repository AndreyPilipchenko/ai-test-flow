# Tasks: Knowledge base with sources

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [research.md](./research.md)

Each task that writes code starts with a failing test. **[P]** means that it can be done at the same time as the others before the next task without a [P].

## Phase 1: Search (PR 1, story 1)

**Goal**: the owner finds the right place, free and without AI.

- [x] T001 [US1] Test, then read both repositories from `origin/main` in agents/knowledge/sources.py: which paths, their kinds and order, what stays out (FR-001, FR-003 to FR-006). Plant a draft, a local file and an evidence log, and show that none gets in (SC-007)
- [x] T002 [US1] Test, then cut passages in agents/knowledge/sources.py: headings, long lists and tables, code blocks, right line in each link
- [x] T003 [US1] Test, then mask real secrets with scripts/mask-secrets.ts, and report their places (FR-024, SC-007)
- [x] T004 [US1] Test, then add the latest results for each version to agents/knowledge/sources.py with the watcher's code (FR-002)
- [x] T005 [US1] Test, then write agents/knowledge/search.py, and the commands `update` and `search` in agents/knowledge/ask.py (FR-008)
- [x] T006 [P] [US5] Draft the first 38 questions with their right places, 8 of them without an answer, in agents/knowledge/questions.json, without the ones about the help center (FR-019, FR-020)
- [x] T007 [P] [US5] Test, then write the search part of agents/knowledge/validate.py: share in the first five, average rank, places that no longer exist (FR-019)
- [x] T008 [US5] The owner checks the 38 questions. Accepted on 2026-12-28
- [x] T009 [US5] Run the search validation in the pull request checks in .github/workflows/ (FR-023)
- [x] T010 [US1] Describe update and search in agents/README.md

**Checkpoint**: the owner searches for the subject of F-001 without its number and finds it.

## Phase 2: Answers (PR 2, story 2)

**Goal**: an answer with checked sources, or "not found".

- [x] T011 [US2] Move model.py and connections.py from agents/root_cause/ to agents/, and make the start of the container usable for both. The existing tests stay as they are apart from imports
- [x] T012 [US2] Test, then add the section `[knowledge]` to agents/settings.py, agents/config.toml and agents/tests/config.toml (FR-011, FR-012)
- [x] T013 [US2] Test, then write agents/knowledge/answer.py with the fake model: made-up answer for the search (FR-025), right answer, wrong source, wrong quote, sent back once, "not found", conflict between sources, instructions inside a source, cancelled (FR-009 to FR-011, SC-003)
- [x] T014 [US2] Test, then add `ask` to agents/knowledge/ask.py: check for secrets, limits for question and day, record of each question (FR-012, FR-016, FR-017)
- [ ] T015 [US2] After the owner agreed: the example question and one without an answer with the real Claude, then the 23 open questions with 10 and with 30 passages, and example case B of spec 002 again, because of T011. Done on 2026-12-28: the example question got six proven statements in 8 s for $0.13, the question about the licence got "not found" in 5 s for $0.11, and case B again "environment, probable" with 2 calls, 15 s and $0.28. Comparison half done, stopped by the limit of the day: for 12 of the 23 questions, the model got a right place 11 times with 10 passages and 12 times with 30, cited one 11 times with both, and never said "not found". One question cost $0.06 with 10 and $0.12 with 30. Open: the other 11, and the decision
- [x] T016 [US2] Describe `ask`, its cost and its records in agents/README.md

**Checkpoint**: the example of the spec works on the command line.

## Phase 3: Slack and metrics (PR 3, stories 3 and 5)

**Goal**: ask in Slack, and see how it is used.

- [x] T017 [US3] Extend docs/features/004-slack-approvals/contracts/local-messages.md: question file, message kind `answer`, buttons `helpful` and `wrong`
- [x] T018 [P] [US3] Test, then let agents/root_cause/watch.py answer questions one after the other in a thread of their own (FR-013)
- [x] T019 [P] [US3] Test, then add `/ask`, the answer and its buttons to approvals/: other user, watcher off, secret in the question, text that looks like a link or a mention, link to a site that is not allowed (FR-013 to FR-016)
- [x] T020 [P] [US5] Test, then add `metrics` to agents/knowledge/ask.py (FR-018)
- [ ] T021 [US3] The owner adds `/ask` to the Slack app. Describe how in docs/features/004-slack-approvals/quickstart.md, and the command in approvals/README.md
- [ ] T022 [US3] After the owner agreed: ask the example question in Slack, press a button, see it in the metrics

**Checkpoint**: question and answer in Slack, with working links.

## Phase 4: Help center and proof (PR 4, stories 4 and 5)

**Goal**: all sources, and numbers that show how good it is.

- [x] T023 [US4] Test, then write agents/knowledge/help_center.py against a made-up site: English only, changed only, article gone, site down or changed, pause between requests (FR-007)
- [x] T024 [US4] First real sync, then a second one without a download (SC-006). Record size and time. Done on 2026-12-28: 159 articles with about 100,000 words in 3 minutes 50 seconds; the second sync downloaded none
- [ ] T025 [US5] Draft 12 more questions, 10 about the help center and 2 without an answer. The owner checks them. Mark four of them as held back, so that it is 13 (FR-019, FR-020)
- [x] T026 [US5] Test, then add answers, the owner's judging and the full report to agents/knowledge/validate.py (FR-019, FR-022, SC-008)
- [ ] T027 [US5] Try meaning search outside the project on the same questions, and record the numbers and the decision in docs/decisions/ (FR-021)
- [ ] T028 [US5] After the owner agreed: answers to the 50 questions with the real Claude. The owner judges 20. Report in docs/features/006-knowledge-base/results.md (SC-001 to SC-005)
- [ ] T029 [US5] Update README.md, agents/README.md and docs/technical-debt.md with what was measured and what was not
- [ ] T030 Run `/speckit-converge` and record its result here

## Order

T001 to T005 in this order; T006 needs nothing. T011 before T013. T017 before T018 and T019. T023 to T026 before T028.

If T027 shows that meaning search is needed, it gets its own tasks here before T028.
