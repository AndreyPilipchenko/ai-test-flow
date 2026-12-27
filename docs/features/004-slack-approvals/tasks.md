# Tasks: Approvals in Slack

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [contracts/approval.md](./contracts/approval.md)

**Tests**: written first and seen to fail.

## Phase 1: Trial

**Stop here and report. No code before all five questions of the plan are answered.**

- [x] T001 Write the owner's steps for the Slack app, the approval bot and the spec merger in docs/features/004-slack-approvals/quickstart.md
- [ ] T002 The owner creates the two GitHub Apps with only the rights listed in the plan (FR-015), the Slack app, a trial environment in `ai-test-flow-tests`, gives the agent bot the right to read runs, and enters the keys
- [x] T003 Try questions 1 and 2 with a temporary trial workflow on `main` of `ai-test-flow-tests`: release a waiting step with the app, then read the decision and its comment in the same run
- [x] T004 Try question 3 with a trial pull request: the spec merger merges it, and is refused when it pushes to `main` directly
- [x] T005 Try a button in Slack without an open port, with the owner and with a second user. Result, 2026-12-26: works for the owner. There was no second user, so T012 must cover another user ID
- [x] T006 Record the results in docs/features/004-slack-approvals/research.md and remove the trial workflow, environment and rule
- [x] T030 Try question 4: a failed run is followed by a waiting run; the failed run stays failed and finished, and a press continues the waiting one
- [x] T031 Try question 5: the agent bot starts the trial workflow with `repository_dispatch`, and it runs from `main` and waits

## Phase 2: Foundation (pull request 2)

- [x] T007 Add approvals/pyproject.toml, uv.lock, Dockerfile and compose.yaml with pinned versions and no port
- [x] T008 Add tests for messages in approvals/tests/test_messages.py: complete text, several parts, too long, Slack formatting, mentions and imitated buttons (FR-005 to FR-007)
- [x] T009 Write approvals/messages.py, with secrets refused as in FR-019
- [x] T010 Add tests for waiting steps in approvals/tests/test_github.py: unknown workflow, other branch, other starter, no longer waiting, no preview or two, no answer from GitHub (FR-008, FR-010, FR-012)
- [x] T011 Write approvals/github.py
- [x] T012 Add tests for presses in approvals/tests/test_bot.py: another user, the same name with another ID, second press, both buttons, old message, restart (FR-009, FR-012, FR-013)
- [x] T013 Write approvals/bot.py
- [x] T032 Test, then write scripts/approval_gate.py: loosened gate, wrong approver, no or two approvals, wrong fingerprint (FR-011, FR-014)
- [x] T014 Run the bot's tests in .github/workflows/pr.yml, and add `approvals/**` as T3 to policy/risk-tiers.json with its test

## Phase 3: User Story 1 - Approve a bug in Slack (pull request 2)

**Independent Test**: ask to file one draft, reject it, ask again and approve

- [x] T015 [US1] Add tests in scripts/publish-bug.test.ts: a draft from a bot branch, a draft with foreign files or links, a changed draft, a wrong approver, a wrong or missing fingerprint, a loosened gate, no bug or two bugs with the tag (FR-010 to FR-014, FR-020 to FR-022)
- [x] T041 Links, folded parts, names of the exact text, and what each button does, in approvals/messages.py and github.py, tests first (FR-005 to FR-007, FR-034, FR-035). Tried in Slack on 2026-12-26 with the texts of F-001 and SPEC-002
- [x] T016 [US1] Change scripts/publish-bug.ts: build the sections, references and links of the contract, read the draft, save preview.json, check the bot's approval, close by tag, and need no merge before either step (FR-001, FR-002)
- [x] T017 [US1] Change .github/workflows/publish.yml: fetch the draft apart from the code, save the preview, accept requests of the agent bot, and use one queue per finding (FR-008)
- [x] T018 [US1] Let agent/open-pr.sh push a draft without a pull request, and describe it in agent/README.md. Add the new keys of `.env` to the names that agent/as-bot.ts keeps back, with a check that the container does not get them (FR-016)
- [x] T019 [US1] The owner replaces themselves with the approval bot as approver of the environment `azure-devops`
- [x] T046 [US1] Test, then let Approve ask once more in approvals/messages.py, and try Go back in Slack (FR-042)

## Phase 4: User Story 3 - Merge finished records together (pull request 2)

**Independent Test**: collect two finished findings and one without a product defect

- [x] T020 [US3] Add tests in scripts/test_collect_records.py: several findings, no product defect, receipt that expires soon, expired receipt (FR-023)
- [x] T021 [US3] Write scripts/collect_records.py, and describe the new flow in findings/README.md

## Phase 5: User Story 2 - Approve a spec in Slack (pull requests 2 and 3)

**Only if T004 worked. Independent Test**: approve one small spec change, then try it together with a test

- [x] T022 [US2] Add tests in scripts/test_spec_approval.py: other file, deleted or renamed file, a file that is not a document, failed or unfinished check, new commit, same spec changed on `main`, a wrong approver, a wrong fingerprint and a loosened gate (FR-003, FR-011, FR-014, FR-018)
- [x] T023 [US2] Write scripts/spec_approval.py: build the preview, check the approval, merge the exact commit
- [x] T024 [US2] Add .github/workflows/approve-spec.yml in `ai-test-flow-tests`
- [x] T025 [US2] The owner creates the environment `spec-approval` with the merger's key, for `main` only (FR-017), and allows the merger to pass the review rule through pull requests only

## Phase 6: User Stories 4 and 6 - Failed runs and statistics (pull request 4)

Together with phase 7 of [spec 002](../002-root-cause-agent/tasks.md), which builds the watcher.

**Independent Test**: one file of each kind, each button once, then `/stats` for a known and an unknown finding

- [x] T033 [US4] Add tests in approvals/tests/test_inbox.py: every row of FR-025, a file that names its own buttons, broken or unknown file, another user, second press, restart, watcher not running, several findings and skipped tests (FR-025, FR-026, FR-028 to FR-030)
- [x] T034 [US4] Write approvals/inbox.py and move all texts to approvals/texts.py (FR-033)
- [x] T035 [US4] Test, then let the watcher publish a draft after Continue and start its request: changed draft, failed push, product defect, unknown cause, other cause (FR-026, FR-027)
- [x] T047 [US4] Test, then add `investigate` to the preview of a request to close a bug, and the button Investigate to the bot: another user, second press, request answered already, no unexplained failure, failure analysed already, watcher not running (FR-043)
- [x] T036 [US6] Test, then add `/stats`: last analysis, one finding, unknown finding, nothing stored, another user (FR-032)

## Phase 7: User Story 5 - Rerun (pull requests 4 and 5)

**Only if T030 worked. Independent Test**: let one run fail, wait, then press Rerun

- [x] T037 [US5] Test, then accept the kind `rerun` in the bot, and refuse a rerun as retest in scripts/publish-bug.ts (FR-031)
- [x] T038 [US5] Test, then write scripts/rerun_approval.py: preview and check of a rerun. Then add .github/workflows/rerun.yml in `ai-test-flow-tests`: only after a failed run of Checks that the owner started by hand on `main`, with the action `test-chatwoot`, and the same version and commit. The title of Checks names the version, because GitHub does not give out the inputs of a run. Publish bug also refuses a second attempt as retest
- [x] T039 [US5] Reruns wait at the environment `spec-approval`, which has the same rules. The owner decided on 2026-12-27 against one of their own

## Phase 9: User Story 7 - Request changes (pull request 4)

After T033 to T035, because the watcher carries it out. **Independent Test**: another wording for one bug, then a new analysis with a hint

- [x] T042 [US7] Try in Slack that the bot can open a window with a choice and a note, and gets both back
- [x] T043 [US7] Test, then add the button and window to the bot: another user, second press, note too long or with a secret, GitHub does not confirm the rejection, fourth version (FR-036 to FR-038, FR-041)
- [x] T044 [US7] Test with the fake model, then let watcher and agent make the new version, and offer the button (`CHANGE_KINDS` in approvals/messages.py): changed quote or confidence after Change the text, a note that claims a cause, a cancelled analysis (FR-039 to FR-041)
- [x] T045 [US7] Try SC-010 with the real model

## Phase 8: Trials and text

- [x] T026 Try SC-003 to SC-006 on GitHub and in Slack. Also try to answer a waiting step with the agent bot's key (FR-016), and confirm in the settings that no app may merge in `ai-test-flow` (FR-004). A real rejection also covers half of T017 in spec 001. Done 2026-12-27; a second Slack user and a second press are covered by tests only
- [ ] T027 Let someone who sees only GitHub name the approver, time and text of a decision (SC-007)
- [x] T028 Update README.md, docs/features/001-bug-approval/quickstart.md and specs/README.md of the test repository
- [ ] T029 With the next real bug: from failed run to closed bug with three presses, then one records pull request (SC-001). With the next changed expectation: one approval in Slack and one pull request for its test (SC-002)
- [x] T040 Try SC-008 and SC-009 in Slack. Done 2026-12-27; a rerun that passes, a second Slack user and a second press are covered by tests only

## Dependencies

- T001 to T006, T030 and T031 come first and can change everything after them. Tasks added on 2026-12-26 have the numbers from T030, so numbers are not in order.
- Each test task comes before its implementation task.
- T019 follows the merge of pull request 2; until then GitHub's button stays. T024 follows it too, because the workflow loads its checks from `main`.
- Results of tasks go into the next pull request that is needed anyway (FR-024).
- User Story 2 comes after User Stories 1 and 3, because it gives an app the right to merge. Phases 6 and 7 do not depend on it.
