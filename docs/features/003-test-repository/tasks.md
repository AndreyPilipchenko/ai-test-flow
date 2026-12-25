# Tasks: Tests and harness

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: required, and seen to fail first (constitution IV).

**Format**: `[ID] [P?] [Story?] Description`. [P] means it can be done in parallel. "PR 1" to "PR 11" are the pull requests in plan.md. In finished tasks, `ai-test-flow-tests/` means the former test repository.

## Phase 1: Setup

- [x] T001 (PR 1) Create the project in `ai-test-flow-tests/package.json`, `tsconfig.json` and `.gitignore` with the pinned versions from plan.md
- [x] T002 (PR 1) Check the harness archive against the SHA-256 in research.md, add it in `ai-test-flow-tests/.harness/vendor/` and run its setup
- [x] T003 (PR 1) Write the settings for writing tests, without a report, in `ai-test-flow-tests/playwright.config.ts`
- [x] T004 (PR 1) Move the health check to `ai-test-flow-tests/tests/app.setup.ts` unchanged
- [x] T005 (PR 1) Write rules and use in `ai-test-flow-tests/CLAUDE.md` and `README.md`

## Phase 2: Foundation

**Purpose**: a run controlled by this repository. Needed by every story.

- [x] T006 (PR 2) Test in `scripts/run-config.test.ts`: the configuration overrules retries, reporters, trace, picture and video settings of the tests, and stops when their settings are missing
- [x] T007 (PR 2) Add the submodule in `.gitmodules`, rewrite `playwright.config.ts`, and remove `tests/chatwoot/`
- [x] T008 (PR 2) Test, then add Evidence.testsCommit (`data-model.md`, "Evidence") in `scripts/collect-evidence.ts`
- [x] T009 (PR 2) Move start, test and evidence steps to `.github/actions/test-chatwoot/action.yml` and use them in `.github/workflows/pr.yml`, with the job names unchanged
- [x] T010 (PR 2) Test, then set the risk tiers in `policy/risk-tiers.json` and `policy/risk-tiers-tests.json`

**Checkpoint**: the health check runs from the submodule against Chatwoot.

## Phase 3: User Story 2 - A report without secrets (P1)

**Goal**: a readable report that is safe to share.

**Independent test**: quickstart rows 5 and 6.

- [x] T011 [US2] (PR 2) Write one failing test for each row of `contracts/build-report.md` in `scripts/build-report.test.ts`, with planted secrets in step names, errors, parameters, attachments and encoded blocks. The same search must find them in unmasked data
- [x] T012 [US2] (PR 2) Write `scripts/build-report.ts`: mask, build, remove analytics, search decoded, compare with the outcomes, delete raw data always
- [x] T013 [US2] (PR 2) Build the report in `.github/actions/test-chatwoot/action.yml`, also after a failed test

**Checkpoint**: a run with a planted secret gives a clean report; a forced error gives none.

## Phase 4: User Story 4 - Calculated case status (P2)

**Goal**: no status line to maintain. It comes before the first test, because a link update with a new test would otherwise fail.

**Independent test**: quickstart row 9.

- [x] T014 [US4] (PR 2) Write failing tests for the table "Case status" of `data-model.md` in `scripts/traceability.test.ts`, including a lost test and a case removed with its test
- [x] T015 [US4] (PR 2) Calculate the status in `scripts/traceability.ts`, read tests from the submodule, and compare with a second folder given as `--base`
- [x] T016 [US4] (PR 2) Give `main` as the base in `.github/workflows/pr.yml`

**Checkpoint**: each row of quickstart 9 is rejected.

## Phase 5: Automatic link update (replaced)

> Built on 2026-12-25 and replaced the same day. It worked when started by hand (#15); an update started by a merge was not seen to succeed.

**Goal**: the link pull request appears after each merge.

- [x] T017 [US3] (PR 3) Ask the owner, then create the environment `link-update` for `main` only. The owner enters the bot's number and key
- [x] T018 [US3] (PR 3) Write `ai-test-flow-tests/.github/workflows/update-link.yml`
- [x] T019 [US3] (PR 3) Write `ai-test-flow-tests/.github/workflows/checks.yml`: risk tier, types, lost or unknown cases, and the tests against Chatwoot with the shared action
- [x] T020 [US3] (PR 3, 4) Merge and watch the first link update. Then require the checks on `main` of the test repository

**Checkpoint**: the bot opened PR 4, and its checks started by themselves.

## Phase 6: User Story 3 - One repository, cases apart from tests (P1)

**Goal**: one pull request is enough for a test change, and a case never changes together with its test.

**Independent test**: quickstart rows 8 and 9.

- [x] T029 [US3] (PR 5) Change the spec for two repositories without a link. Merged in #16, replaced by T043

> T030 to T042 of the two-repository version were not merged and are replaced by the tasks below. Their numbers are not used again.

- [ ] T043 [US3] (PR 6) Change this spec and its documents, write `docs/decisions/0006-one-repository.md`, update `CLAUDE.md` and the constitution. Merging approves it
- [ ] T044 [US3] (PR 7) Move the test project to `automation/` without the harness archive; remove the submodule and `.gitmodules`; correct the paths in `playwright.config.ts`, `package.json`, `scripts/`, `agent/` and `.github/`; install it in `.github/actions/test-chatwoot/action.yml`
- [ ] T045 [US3] (PR 7) Keep the old checks on `main` working for this one pull request: leave a file `ai-test-flow-tests/package.json` and the submodule option of the `main` checkout. Remove both in PR 8
- [ ] T046 [US3] (PR 7) Write failing tests, then `scripts/check_case_changes.py` as in "Case change" of `data-model.md`; run its tests in `.github/workflows/pr.yml`, and make a crash of the risk tier step visible there
- [ ] T047 [US3] (PR 7) Test, then reject a missing test project, missing specs and a test file with two cases in `scripts/traceability.ts`; remove `testsCommit` from `scripts/collect-evidence.ts`
- [ ] T048 [US3] (PR 7) Test, then set one policy in `policy/risk-tiers.json`: `specs/**` and tests T1, page files T2, `harness/**` and the settings of `automation/` T3. Delete `policy/risk-tiers-tests.json`
- [ ] T049 [US3] (PR 7) Remove the status lines from `specs/SPEC-001-transcript-privacy/test-cases.md` and their description from `specs/README.md`
- [ ] T050 [US3] After PR 7, the owner deletes the environment `link-update` in `ai-test-flow-tests` and archives that repository
- [ ] T051 [US3] (PR 8) Run the check for case changes from `main` in `.github/workflows/pr.yml`; before PR 7 is merged, `main` does not have it. Then run quickstart rows 8 and 9, including a trial pull request that must be blocked

**Checkpoint**: a case and a test cannot change together, and the second repository is no longer used.

## Phase 7: User Story 4 - Outdated tests become visible (P2)

**Goal**: a changed case is shown as outdated until its test is reviewed.

**Independent test**: quickstart rows 10 and 11.

- [ ] T052 [US4] (PR 8) Write failing tests for the tables "Case status" and "Case fingerprint" of `data-model.md` in `scripts/traceability.test.ts`, then calculate both in `scripts/traceability.ts` and show the current fingerprint for each outdated or missing one
- [ ] T053 [US4] (PR 8) Test, then write `cases.json` to the evidence in `scripts/collect-evidence.ts`
- [ ] T054 [US4] (PR 8) Test, then refuse to close a bug unless `cases.json` says `automated` for its case, in `scripts/publish-bug.ts`; add the rule to `docs/features/001-bug-approval/spec.md`

**Checkpoint**: quickstart rows 10 and 11 give the expected results.

## Phase 8: Our own harness

**Independent test**: quickstart rows 7 and 12.

- [ ] T055 (PR 9) Unpack release 5.1.0 into `harness/` after checking its SHA-256, without the parts listed in plan.md; keep the licences and note the origin in `harness/ORIGIN.md`
- [ ] T056 (PR 9) Make the first three changes of "Changes in the harness copy" in plan.md. Add a test to the harness that `../specs` can be read, and that other folders and links cannot
- [ ] T057 (PR 9) Remove the commands that write to Azure DevOps or Jira, their skill steps and their tests, and the advice about skips and retries. Stop and report if this needs more than small changes elsewhere
- [ ] T058 (PR 9) Run its own tests and the readiness check on our copy, and compare them with the archive. Run its tests in `.github/workflows/pr.yml` when `harness/` changes
- [ ] T059 (PR 9) Write the rules in `automation/CLAUDE.md`, `automation/AGENTS.md` and `automation/README.md`: cases are read-only here, and the harness is ours

**Checkpoint**: the harness runs from our copy, reads the approved case, and cannot write one elsewhere.

## Phase 9: User Story 1 - The first test, trusted (P1)

**Goal**: the #10824 test in its new home, proven.

**Independent test**: quickstart rows 1 to 4.

- [ ] T021 [US1] (PR 10) Move the test, its page files and data to `automation/tests/`, `automation/src/` and `automation/resources/`. Add `@TC-001` and its case fingerprint, keep every check, keep only the helpers in use
- [ ] T022 [US1] (PR 10) Run quickstart rows 1 to 4 on the moved test and save the results for the pull request text
- [ ] T024 [US1] (PR 10) The owner starts the bot pull request and merges it

**Checkpoint**: TC-001 is automated on `main`, with a report.

## Phase 10: Finish

- T023 (bot in the test repository) is no longer needed; T044 removes its code. T025 is part of T049, and T026 of T043
- [ ] T027 [P] (PR 11) Update `README.md` and `docs/technical-debt.md`
- [ ] T028 (PR 11) Run the rest of quickstart.md, then `/speckit-converge`

## Dependencies

- PR 6 to PR 11 in this order.
- PR 8 comes before the first test, so that it records its fingerprint from the start.
- US1 has the highest value but comes last: its proof needs the run (Phase 2), its report needs US2, and the case check and fingerprint must exist first.

## Parallel work

- Within PR 7, T046, T047 and T048 are independent. PR 8 and PR 9 touch different files and can be prepared at the same time.
