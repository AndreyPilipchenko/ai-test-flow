# Tasks: Bug approval

**Input**: Design documents from `docs/features/001-bug-approval/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/publish-command.md

**Tests**: required and written first (constitution IV).

## Phase 1: Setup

- [x] T001 Redact values of variables such as `AZURE_DEVOPS_TOKEN_RESTRICTED`, with a test, in src/core/redact.ts

## Phase 2: Foundational

**Purpose**: test runs from `main` that can serve as proof, and findings that hold the bug text

- [x] T002 [P] Add tests for versions and bug text to scripts/check-finding.test.ts
- [x] T003 Check `Finding.affectedVersion`, `Finding.fixedVersion` and `Finding.bug.md` as defined in data-model.md, in scripts/check-finding.ts
- [x] T004 [P] Create .github/workflows/pr.yml: checks with scripts from `main`, Chatwoot tests, redacted `evidence` artifact, manual start with a version
- [x] T005 Remove .github/workflows/m0-chatwoot-trial.yml and tests/chatwoot/trial-10824-transcript.ts

## Phase 3: User Story 1 - File a bug from an accepted finding (P1) MVP

**Goal**: one approved finding becomes exactly one bug

**Independent Test**: `node --test scripts/publish-bug.test.ts`, tests named "file"

- [x] T006 [US1] Add tests for preview, refusals, duplicates and uncertain results of filing in scripts/publish-bug.test.ts
- [x] T007 [US1] Implement the start, gate, run and evidence checks and the preview in scripts/publish-bug.ts (`Request.finding`, `Request.action`, `Request.retestRun` as defined in data-model.md)
- [x] T008 [US1] Implement filing with read-back in scripts/publish-bug.ts
- [x] T009 [US1] Create .github/workflows/publish.yml with preview and approved write jobs

## Phase 4: User Story 2 - Close a bug after a passing retest (P2)

**Goal**: a passing retest on the fixed version closes the bug

**Independent Test**: `node --test scripts/publish-bug.test.ts`, tests named "close"

- [x] T010 [US2] Add tests for closing and its refusals in scripts/publish-bug.test.ts
- [x] T011 [US2] Implement closing in scripts/publish-bug.ts

## Phase 5: User Story 3 - Check later who approved what (P3)

**Goal**: a receipt that needs no Azure DevOps access

**Independent Test**: read a receipt and follow its link to the approval

- [x] T012 [US3] Add tests for receipt content and secrets in scripts/publish-bug.test.ts
- [x] T013 [US3] Write the receipt with `Receipt.result` as defined in data-model.md, in scripts/publish-bug.ts

## Phase 6: Polish

- [x] T014 [P] Add scripts/check-work-item-links.test.ts, scripts/check-work-item-links.ts and .github/workflows/pr-text.yml (FR-018)
- [x] T015 [P] Document the finding format in findings/README.md
- [x] T016 Run actionlint on .github/workflows/
- [x] T017 After the merge, follow quickstart.md for real: reject one request, attempt an approval as the bot, then file and close F-001. Done 2026-12-25: filed and closed as bug 2. Done later in the trials of spec 004: requests rejected in Slack wrote nothing, and the agent bot's answer to a waiting step was refused ([results](../004-slack-approvals/research.md))

## Dependencies

- T001 to T005 come first. US2 needs a receipt from US1. US3 reads the receipts of both.
- Each test task comes before its implementation task and must be seen to fail.
- [P] tasks touch different files.

## Implementation Strategy

US1 alone is useful: it files approved bugs. US2 and US3 complete the loop. All three ship in one pull request, because a filed bug that cannot be closed is only half a demonstration.
