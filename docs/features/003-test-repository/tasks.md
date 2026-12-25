# Tasks: Test repository

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: required, and seen to fail first (constitution IV).

**Format**: `[ID] [P?] [Story?] Description`. [P] means it can be done in parallel. "PR 1" to "PR 7" are the pull requests in plan.md. Paths that start with `ai-test-flow-tests/` are in the test repository.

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

## Phase 5: User Story 3 - Automatic link update (P2)

**Goal**: the link pull request appears after each merge.

**Independent test**: quickstart rows 7 and 8.

- [ ] T017 [US3] (PR 3) Ask the owner, then create the environment `link-update` for `main` only. The owner enters the bot's number and key
- [ ] T018 [US3] (PR 3) Write `ai-test-flow-tests/.github/workflows/update-link.yml` as in `contracts/link-update.md`, following the "Link update" rules of `data-model.md`
- [ ] T019 [US3] (PR 3) Write `ai-test-flow-tests/.github/workflows/checks.yml`: risk tier, types, lost or unknown cases, and the tests against Chatwoot with the shared action
- [ ] T020 [US3] (PR 3, 4) Merge and watch the first link update. Then require the checks on `main` of the test repository

**Checkpoint**: PR 4 opened by itself, with its checks started.

## Phase 6: User Story 1 - The first test, trusted (P1)

**Goal**: the #10824 test in its new home, proven.

**Independent test**: quickstart rows 1 to 4.

- [ ] T021 [US1] (PR 5) Move the test, its page files and data to `ai-test-flow-tests/tests/`, `src/` and `resources/`. Add `@TC-001`, keep every check, keep only the helpers in use
- [ ] T022 [US1] (PR 5) Run quickstart rows 1 to 4 on the moved test and save the results for the pull request text
- [ ] T023 [US1] (PR 5) Let the bot work in the test repository in `agent/as-bot.ts` and `agent/open-pr.sh`; add a case to `agent/open-pr.test.ts` if it exists, otherwise to the script tests. The script change itself belongs to PR 2
- [ ] T024 [US1] (PR 5, 6) The owner starts the bot pull request, merges it, and merges the link update

**Checkpoint**: TC-001 is automated on `main`, with a report.

## Phase 7: Finish

- [ ] T025 [P] (PR 7) Remove the status lines from `specs/SPEC-001-transcript-privacy/test-cases.md` and their description from `specs/README.md`
- [ ] T026 [P] (PR 7) Write `docs/decisions/0005-test-repository.md` with the harness result, its cost and the reasons against a fork
- [ ] T027 [P] (PR 7) Update `README.md` and `docs/technical-debt.md`
- [ ] T028 (PR 7) Run the rest of quickstart.md, then `/speckit-converge`

## Dependencies

- PR 1 → PR 2 → PR 3 → PR 4 → PR 5 → PR 6 → PR 7
- US1 has the highest value but comes last: its proof needs the run (Phase 2), its report needs US2, and its link update needs US3 and US4.

## Parallel work

- Phases 3 and 4 touch different scripts and can be done side by side after Phase 2.
- T025, T026 and T027 are independent.

## Strategy

The smallest useful result is Phases 1 to 4 plus US1, with the link updated by hand. US3 then removes the hand work. If the bot's key is not wanted in the end, US3 can be left out without changing the rest.
