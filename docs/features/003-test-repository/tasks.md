# Tasks: Test repository

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: required, and seen to fail first (constitution IV).

**Format**: `[ID] [P?] [Story?] Description`. [P] means it can be done in parallel. "PR 1" to "PR 13" are the pull requests in plan.md. Paths that start with `ai-test-flow-tests/` are in the test repository.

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

## Phase 5: Automatic link update (replaced by Phase 6)

> Built on 2026-12-25 and replaced the same day. It worked when started by hand (#15); an update started by a merge was not seen to succeed.

**Goal**: the link pull request appears after each merge.

- [x] T017 [US3] (PR 3) Ask the owner, then create the environment `link-update` for `main` only. The owner enters the bot's number and key
- [x] T018 [US3] (PR 3) Write `ai-test-flow-tests/.github/workflows/update-link.yml`
- [x] T019 [US3] (PR 3) Write `ai-test-flow-tests/.github/workflows/checks.yml`: risk tier, types, lost or unknown cases, and the tests against Chatwoot with the shared action
- [x] T020 [US3] (PR 3, 4) Merge and watch the first link update. Then require the checks on `main` of the test repository

**Checkpoint**: the bot opened PR 4, and its checks started by themselves.

## Phase 6: User Story 3 - One repository for cases and tests (P1)

**Goal**: one pull request is enough for a test change, and a case never changes together with its test.

**Independent test**: quickstart rows 7 to 9.

- [x] T029 [US3] (PR 5) Change this spec and its plan, write `docs/decisions/0005-test-repository.md`, update `CLAUDE.md` and the constitution. Merging approves it
- [x] T043 [US3] (PR 12) Correct this spec, its documents and `docs/features/001-bug-approval/spec.md`: where tests run, and what the harness may do with cases. Write `docs/decisions/0006-test-runs-and-case-changes.md`. Merging approves it
- [x] T030 [US3] (PR 6) Copy `specs/` to `ai-test-flow-tests/specs/`; remove the status lines from `test-cases.md` and their description from `README.md`. Delete `ai-test-flow-tests/.github/workflows/update-link.yml`, which needed a second pull request. Then the owner deletes the environment `link-update`
- [x] T031 [US3] (PR 7) Write failing tests, then `scripts/check_case_changes.py` as in "Case change" of `data-model.md`; run its tests in `.github/workflows/pr.yml`
- [x] T032 [US3] (PR 7) Test, then read specs from `ai-test-flow-tests/specs/` in `scripts/traceability.ts`, and fail if there are none or if a test file names two cases; correct the messages about the submodule there and in `scripts/collect-evidence.ts`
- [x] T033 [US3] (PR 7) Remove the submodule, `.gitmodules` and `specs/`; ignore the folder; download the test repository in `.github/workflows/pr.yml` and `agent/open-pr.sh`; make a crash of the risk tier step visible
- [x] T034 [US3] (PR 7) Test, then set the risk tiers: `specs/**` T1 and `harness/**` T3 in `policy/risk-tiers-tests.json`; remove both old entries from `policy/risk-tiers.json`
- [x] T035 [US3] (PR 8) Use the new check and the base branch's own specs in `ai-test-flow-tests/.github/workflows/checks.yml`. Let the owner start it by hand on `main` for v4.20.3 or v4.20.0, as `.github/workflows/pr.yml` allows today, and remove that start from `pr.yml` in PR 13
- [x] T036 [US3] (PR 8) After its merge, run quickstart rows 7 to 9, including a trial pull request that must be blocked. Not tried on GitHub: a case removed with its test, because it needs a second spec

**Checkpoint**: a case and a test cannot change together, and no key is left in the test repository.

## Phase 6b: User Story 4 - Outdated tests become visible (P2)

**Goal**: a changed case is shown as outdated until its test is reviewed.

**Independent test**: quickstart rows 10 and 11.

- [x] T039 [US4] (PR 12) Add the case fingerprint to this spec and its documents, together with T043
- [x] T040 [US4] (PR 13) Write failing tests for the tables "Case status" and "Case fingerprint" of `data-model.md` in `scripts/traceability.test.ts`, then calculate both in `scripts/traceability.ts` and show the current fingerprint for each outdated or missing one
- [x] T041 [US4] (PR 13) Test, then write `cases.json` to the evidence in `scripts/collect-evidence.ts`
- [x] T042 [US4] (PR 13) Test, then refuse to close a bug unless `cases.json` says `automated` for its case, in `scripts/publish-bug.ts`; the rule is in `docs/features/001-bug-approval/spec.md`
- [x] T044 [US3] (PR 13) Try whether the built-in token of `.github/workflows/publish.yml` can read a run and download its evidence from the test repository. Stop and ask the owner if it needs another key. Result, 2026-12-25: it can, because the test repository is public
- [x] T045 [US3] (PR 13) Test, then accept proof only from a run of `checks.yml` started by hand on `main` of the test repository, in `scripts/publish-bug.ts`: compare Evidence.testsCommit (`data-model.md`, "Evidence") with the commit of the run. Correct the contracts and quickstart in `docs/features/001-bug-approval/`. Run quickstart row 12. Result, 2026-12-25: the run from `main` was accepted and closed bug 2. A run of a pull request branch and one of the main repository were refused; these two were tried with the preview code on a computer, against the real runs, because F-001 was already closed

**Checkpoint**: quickstart rows 10 and 11 give the expected results.

## Phase 7: Our own harness

- [x] T037 (PR 9) Put the unpacked release in `ai-test-flow-tests/harness/` as `file:harness`, with the first two changes of "Changes in the harness copy" in plan.md. Its own tests, `setup` and `check` must give the same result as the archive. Stop and report if it needs more than small fixes
- [x] T046 (PR 9) Make the other two changes of that table, with the tests they concern. Search the copy for commands that still write to Azure DevOps or Jira. Run quickstart row 13
- [x] T038 (PR 9) Replace the archive in `ai-test-flow-tests/package.json`, keep the licence, note the release and its checksum, and update `CLAUDE.md`, `AGENTS.md` and `README.md` there

**Checkpoint**: the harness runs from our copy, and the archive is gone.

## Phase 8: User Story 1 - The first test, trusted (P1)

**Goal**: the #10824 test in its new home, proven.

**Independent test**: quickstart rows 1 to 4.

- [x] T021 [US1] (PR 10) Move the test, its page files and data to `ai-test-flow-tests/tests/`, `src/` and `resources/`. Add `@TC-001` and its case fingerprint, keep every check, keep only the helpers in use
- [x] T022 [US1] (PR 10) Run quickstart rows 1 to 4 on the moved test and save the results for the pull request text
- [x] T023 [US1] (PR 10) Let the bot work in the test repository in `agent/as-bot.ts` and `agent/open-pr.sh`; add a case to `agent/open-pr.test.ts` if it exists, otherwise to the script tests. The script change itself belongs to PR 2
- [x] T024 [US1] (PR 10) The owner starts the bot pull request and merges it

**Checkpoint**: TC-001 is automated on `main`, with a report.

## Phase 9: Finish

- T025 is part of T030, and T026 of T029
- [x] T027 [P] (PR 11) Update `README.md` and `docs/technical-debt.md`
- [x] T028 (PR 11) Run the rest of quickstart.md, then `/speckit-converge`. Result, 2026-12-25: row 6 tried on the report of run 51832255100, which opened with the network off and sent no request in either state. Rows 5 and 9 to 11 are covered by automated tests. Two gaps, see Phase 10

## Dependencies

- PR 1 to PR 11 in this order. PR 12 comes first of those still open. PR 13 comes after PR 8 and before PR 10, so that the first test already records its fingerprint. Each repository's checks use the other's `main`.
- PR 7 comes before the first test, or the old guards would reject it.
- US1 has the highest value but comes last: its proof needs the run (Phase 2), its report needs US2, and its case must be in its final place (US3).

## Parallel work

- Phases 3 and 4 touched different scripts. From Phase 6 on, the pull requests depend on each other.
- Within PR 7, T031, T032 and T034 are independent.

## Phase 10: Convergence

- [x] T047 The owner deletes the environment `link-update` in `ai-test-flow-tests`. It still holds the bot's key, which can change the main repository, although no workflow uses it per FR-021, SC-005 (contradicts). Done 2026-12-25: no environment and no repository secret is left there
- [x] T048 Try on GitHub that a pull request may remove a case together with its test, once a second spec exists per US3/AC4 (partial). Done 2026-12-25: [trial 13](https://github.com/AndreyPilipchenko/ai-test-flow-tests/pull/13) removed SPEC-002 with its test, both checks passed, and it was closed without merging
