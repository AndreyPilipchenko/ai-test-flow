# Tasks: Test case writing

**Input**: [spec.md](./spec.md), [plan.md](./plan.md)

Each task that writes code starts with a failing test. **[P]** means that it can be done at the same time as the others before the next task without a [P].

## Phase 1: Harness (PR 1, in ai-test-flow-tests, story 3)

**Goal**: one short set of rules, one check, usable by hand.

- [x] T001 [US3] Run the harness's own tests on `main` and note the result, so that later differences can be explained (FR-021)
- [x] T002 [US3] Test, then write harness/scripts/cases.mjs with `check` and `write`, and add it to harness/scripts/cli.mjs. Tests in harness/harness-tests/cases.test.mjs: approved cases of SPEC-001 to SPEC-003, unknown criterion, criterion without proof or question, wrong or used number, step without expected result, `|` and line breaks, existing cases kept exactly (FR-005, FR-011, FR-019)
- [x] T003 [P] [US3] Shorten harness/.agents/skills/test-case-design/SKILL.md to our rules, our format and the new command. A missing decision becomes a question if nobody can answer (FR-003, FR-004, FR-018)
- [x] T004 [P] [US3] Test, then correct the start message in harness/scripts/hooks/guard.mjs (FR-020)
- [x] T005 [US3] Describe the form of a draft in harness/docs/test-case-design.md, and list all changes in harness/OUR-CHANGES.md
- [x] T006 [US3] Run setup again and all harness tests. Compare with T001 and explain every difference (FR-021)

**Checkpoint**: the owner checks SPEC-003 with one command. A copy with AC-9 is refused.

## Phase 2: Preparation (PR 2)

- [x] T007 Write the exception into CLAUDE.md, .specify/memory/constitution.md and docs/decisions/0004-python-agents.md, and the result of the comparison into docs/decisions/0006-test-runs-and-case-changes.md
- [x] T008 [P] Test, then add the section `[test-cases]` to agents/settings.py, agents/config.toml and agents/tests/config.toml, and the folder to agents/Dockerfile. Any provider but claude-code is refused (FR-023)
- [x] T009 [P] Test, then let agents/connections.py offer Read, Glob and Grep in one folder, without `--allowedTools`. All other agents stay without tools, and a run with any other tool list is cancelled (FR-022)
- [x] T010 Write agents/test_cases/check_reading.py from the try in the plan, run it in the agent image, and require it in agents/README.md before each update of Claude Code (SC-006)
- [x] T011 [P] Test, then give the passage choice and the container start in agents/requirement_review/review.py parameters for agent and kinds. Its existing tests stay as they are (FR-007, FR-008)
- [x] T012 [P] Test, then keep agents/test_cases/examples/ out of the knowledge base in agents/knowledge/sources.py

## Phase 3: Writing (PR 2, story 1)

**Goal**: a checked draft with a proof for each criterion.

- [x] T013 [US1] Test, then write agents/test_cases/addresses.py: list from the image without network, kept for each image, method and path, placeholders, made-up address (FR-006)
- [x] T014 [US1] Test, then prepare a run in agents/test_cases/write.py: refusals before any cost, checkout without history, only uncovered criteria, next free number, passages, `--measure` (FR-001, FR-002, FR-005, FR-008, FR-024)
- [x] T015 [US1] Test, then write agents/test_cases/draft.py and its prompts with the fake model: harness's rules and check, wrong address, passage that was not given, reviewer without the writer's reasons, two returns, last correct version kept, open objections, limit reached, instructions in the spec (FR-003, FR-004, FR-006, FR-009 to FR-013, FR-025, SC-004)
- [x] T016 [US1] Test, then show the draft: questions and objections first, proofs, passages, date of the knowledge base, draft.md, continuing without cost (FR-010, FR-014, SC-007)
- [x] T017 [US1] Describe command, cost and records in agents/README.md
- [x] T018 [US1] Write the made-up spec about a part of Chatwoot that has an approved finding, with one criterion that cannot be tested, and 10 new faults in agents/test_cases/examples/. At least 4 come from gaps that reviewers found in the trials. The owner checks them and may add some, before the first real run (SC-001, SC-002, SC-005)
- [x] T019 [US1] After the owner updated the knowledge base and agreed to the cost: one real run for each of the two specs with `--measure`, at most $8 together. Record faults noticed, questions, passages used, time and cost in docs/features/008-test-cases/results.md (SC-001, SC-002, SC-005)
- [ ] T020 [US1] The owner compares both sets of cases for SPEC-003, without being told which is which. Record the answer (SC-003). Open: on 2026-12-29 the owner left the decision to Claude, who knew which set was which. Repeat it with the next real spec in T025

**Checkpoint**: the owner reads a draft for a real spec, stops, and sees it again after a restart.

## Phase 4: Changing and accepting (PR 3, story 2)

**Goal**: from a draft to `test-cases.md`.

- [x] T021 [US2] Test, then write agents/test_cases/change.py and its prompt with the fake model: one case changed, all others the same, wish against the spec, wish in another language, reviewed by a new reviewer, sent back once at most, open objection shown, limit reached before the review (FR-012, FR-013, FR-015, SC-004)
- [x] T022 [US2] Test, then accept in agents/test_cases/write.py: difference, `y` and `n`, spec or file changed in between, number taken in the meantime, existing text and line endings kept, draft from `--measure` refused (FR-016)
- [x] T023 [US2] Test that no part of agents/test_cases/ can commit, push or reach GitHub, Slack or Azure DevOps (FR-017)
- [x] T024 [US2] After the owner agreed to the cost: one real change with its review, at most $1.50. Add it to results.md, and say whether the limit fits

## Phase 5: Proof (PR 3)

- [ ] T025 The owner uses the agent for the next real spec, and says after the merge whether it was worth time and cost. Record rounds, time and cost (SC-008). Partly done on 2026-12-30 for one new criterion of SPEC-003, see results.md. Open for a completely new spec
- [x] T026 Update README.md, agents/README.md and docs/technical-debt.md with what was measured and what was not
- [x] T027 Run `/speckit-converge` and record its result here. Done on 2026-12-30: one gap, see T028. SC-003 and SC-008 stay open, they need the owner and a real spec

## Phase 6: Convergence

- [x] T028 Tell the writer that the open questions of a spec are not decided, in agents/test_cases/prompts/write.md, per Edge Cases (missing)
- [x] T029 Test, then let a new case also name criteria that have a case already, in agents/test_cases/draft.py and prompts/write.md. The first real use lost a paid round to the old rule (FR-005)

## Order

T001 to T006 are merged first, because the agent reads the harness from `main`. T007 to T012 before T013 to T016, which follow in this order. T018 can start at any time, because it writes no code. T019 needs T016 and T018. T021 before T022.

T025 waits for a new requirement from the owner. If there is none yet, PR 3 is merged with T025 open.
