# Tasks: Approvals in Slack

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [contracts/approval.md](./contracts/approval.md)

**Tests**: written first and seen to fail.

## Phase 1: Trial

**Stop here and report. No code before all three questions of the plan are answered.**

- [ ] T001 Write the owner's steps for the Slack app, the approval bot and the spec merger in docs/features/004-slack-approvals/quickstart.md
- [ ] T002 The owner creates the two GitHub Apps with only the rights listed in the plan (FR-015), the Slack app, a trial environment in `ai-test-flow-tests`, and enters the keys
- [ ] T003 Try questions 1 and 2 with a trial workflow on a branch of `ai-test-flow-tests`: release a waiting step with the app, then read the decision and its comment in the same run
- [ ] T004 Try question 3 with a trial pull request: the spec merger merges it, and is refused when it pushes to `main` directly
- [ ] T005 Try a button in Slack without an open port, with the owner and with a second user
- [ ] T006 Record the results in docs/features/004-slack-approvals/research.md and remove the trial branch, environment and rule

## Phase 2: Foundation (pull request 2)

- [ ] T007 Add approvals/pyproject.toml, uv.lock, Dockerfile and compose.yaml with pinned versions and no port
- [ ] T008 Add tests for messages in approvals/tests/test_messages.py: complete text, several parts, too long, Slack formatting, mentions and imitated buttons (FR-005 to FR-007)
- [ ] T009 Write approvals/messages.py, with secrets refused as in FR-019
- [ ] T010 Add tests for waiting steps in approvals/tests/test_github.py: unknown workflow, other branch, other starter, no longer waiting, no preview or two, no answer from GitHub (FR-008, FR-010, FR-012)
- [ ] T011 Write approvals/github.py
- [ ] T012 Add tests for presses in approvals/tests/test_bot.py: another user, the same name with another ID, second press, both buttons, old message, restart (FR-009, FR-012, FR-013)
- [ ] T013 Write approvals/bot.py
- [ ] T014 Run the bot's tests in .github/workflows/pr.yml, and add `approvals/**` as T3 to policy/risk-tiers.json with its test

## Phase 3: User Story 1 - Approve a bug in Slack (pull request 2)

**Independent Test**: ask to file one draft, reject it, ask again and approve

- [ ] T015 [US1] Add tests in scripts/publish-bug.test.ts: a draft from a bot branch, a draft with foreign files or links, a changed draft, a wrong approver, a wrong or missing fingerprint, a loosened gate, no bug or two bugs with the tag (FR-010 to FR-014, FR-020 to FR-022)
- [ ] T016 [US1] Change scripts/publish-bug.ts: read the draft, save preview.json, check the bot's approval, close by tag, and need no merge before either step (FR-001, FR-002)
- [ ] T017 [US1] Change .github/workflows/publish.yml: fetch the draft apart from the code and save the preview
- [ ] T018 [US1] Let agent/open-pr.sh push a draft without a pull request, and describe it in agent/README.md
- [ ] T019 [US1] The owner replaces themselves with the approval bot as approver of the environment `azure-devops`

## Phase 4: User Story 3 - Merge finished records together (pull request 2)

**Independent Test**: collect two finished findings and one without a product defect

- [ ] T020 [US3] Add tests in scripts/test_collect_records.py: several findings, no product defect, receipt that expires soon, expired receipt (FR-023)
- [ ] T021 [US3] Write scripts/collect_records.py, and describe the new flow in findings/README.md

## Phase 5: User Story 2 - Approve a spec in Slack (pull requests 2 and 3)

**Only if T004 worked. Independent Test**: approve one small spec change, then try it together with a test

- [ ] T022 [US2] Add tests in scripts/test_spec_approval.py: other file, deleted or renamed file, a file that is not a document, failed or unfinished check, new commit, same spec changed on `main`, a wrong approver, a wrong fingerprint and a loosened gate (FR-003, FR-011, FR-014, FR-018)
- [ ] T023 [US2] Write scripts/spec_approval.py: build the preview, check the approval, merge the exact commit
- [ ] T024 [US2] Add .github/workflows/approve-spec.yml in `ai-test-flow-tests`
- [ ] T025 [US2] The owner creates the environment `spec-approval` with the merger's key, for `main` only (FR-017), and allows the merger to pass the review rule through pull requests only

## Phase 6: Trials and text

- [ ] T026 Try SC-003 to SC-006 on GitHub and in Slack. Also try to answer a waiting step with the agent bot's key (FR-016), and confirm in the settings that no app may merge in `ai-test-flow` (FR-004). A real rejection also covers half of T017 in spec 001
- [ ] T027 Let someone who sees only GitHub name the approver, time and text of a decision (SC-007)
- [ ] T028 Update README.md, docs/features/001-bug-approval/quickstart.md and specs/README.md of the test repository
- [ ] T029 With the next real bug: from draft to closed bug with two decisions, then one records pull request (SC-001). With the next changed expectation: one approval in Slack and one pull request for its test (SC-002)

## Dependencies

- T001 to T006 come first and can change everything after them.
- Each test task comes before its implementation task.
- T019 follows the merge of pull request 2; until then GitHub's button stays. T024 follows it too, because the workflow loads its checks from `main`.
- Results of tasks go into the next pull request that is needed anyway (FR-024).
- User Story 2 comes last, because it gives an app the right to merge.
