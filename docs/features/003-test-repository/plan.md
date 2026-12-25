# Implementation Plan: Test repository

**Branch**: `feature/m1a-test-repository` | **Date**: 2026-12-25 | **Spec**: [spec.md](./spec.md)

## Summary

`ai-test-flow-tests` holds the specs, cases, tests, their helpers and our copy of the harness. This repository keeps everything that judges a run: which settings apply, how results are recorded, how secrets are masked, how the report is built, and which changes may come together. A test change therefore cannot loosen its own checks. Tests run in the test repository, with the newest rules from here, and the evidence names both commits. Bug approval takes its proof from those runs.

> **Changed on 2026-12-25.** The first version linked one commit as a submodule and let the bot open a pull request for each update. It was built and worked, and is now replaced: [decision 0005](../../decisions/0005-test-repository.md). Where tests run and what the harness may do was added later: [decision 0006](../../decisions/0006-test-runs-and-case-changes.md).

## Technical Context

**Language/Version**: TypeScript on Node 24, run directly without a build. Python 3.12, standard library only, for the check of case changes

**Primary Dependencies**: in the test repository only: Playwright 1.63.0, our harness (from iTestFlow-Harness 5.1.0), `allure-playwright` and `allure-js-commons` 3.13.0, `allure` 3.19.1. In this repository: none new

**Storage**: files. The report is part of the evidence artifact of each run

**Testing**: `node --test` and `unittest` for scripts; real Chatwoot runs for the moved test

**Target Platform**: GitHub-hosted Ubuntu 24.04; the agent container for the harness

**Project Type**: command line scripts, workflows and a Playwright project

**Performance Goals**: a test change needs one pull request

**Constraints**: both repositories are public; pull request checks get no secrets

**Scale/Scope**: one owner, one test at first

## Constitution Check

| Principle | Design | Result |
|---|---|---|
| **I. A person decides** | Only the owner merges, in both repositories. Expected results are approved apart from tests | Pass |
| **II. Evidence before claims** | The moved test is proven again. The report must agree with the recorded outcomes | Pass |
| **III. Spec first** | The spec was merged in #12 before the first plan. Its change is merged before the new parts are built | Pass |
| **IV. Test first** | Every refusal gets a test that is seen to fail first. No check in the moved test changes | Pass |
| **V. Smallest change** | Two new scripts, one shared action. The link and its workflow are removed. The harness copy changes only where the trial or the protection of cases needs it | Pass |
| **Limits: Python for new checks** | `check_case_changes.py` is Python. `build-report.ts` is TypeScript, because it uses the masking that Playwright's reporter loads. `traceability.ts` stays TypeScript for new paths and the case fingerprint | Two exceptions, see below |

Checked again after the change: two exceptions.

## Project Structure

### Documentation (this feature)

```text
docs/features/003-test-repository/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md
└── contracts/build-report.md
```

### Source Code

```text
ai-test-flow (this repository)
├── ai-test-flow-tests/                      clone of the test repository, ignored by Git
├── playwright.config.ts                     takes the tests' settings, then sets its own rules
├── scripts/build-report.ts                  masks, builds and searches the report
├── scripts/traceability.ts                  calculated status, lost tests
├── scripts/check_case_changes.py            case and test changes stay apart
├── scripts/collect-evidence.ts              records the commits of both repositories
├── .github/actions/test-chatwoot/action.yml start, test, evidence; used by both repositories
├── scripts/publish-bug.ts                   accepts proof only from the test repository
├── .github/workflows/pr.yml                 tries changes made here against the newest tests
├── policy/risk-tiers.json, risk-tiers-tests.json
└── agent/as-bot.ts, open-pr.sh              can also work in the test repository

ai-test-flow-tests
├── specs/                                   specs and test cases
├── tests/, src/, resources/                 tests, page files, test data
├── harness/                                 our copy of the harness, with its licence
├── playwright.config.ts                     settings for writing tests; no report
├── .harness/                                harness settings
└── .github/workflows/checks.yml             pull requests, and runs started by the owner
```

**Structure Decision**: the test repository says *what to test and how*, this one decides *what counts as a result* and which changes may come together.

## Changes in the harness copy

Tried on 2026-12-25 with the unpacked release next to the test project. With the first two changes it gave the same readiness result as the archive, and 222 of its own tests passed in both. The tried copy could also read cases outside its project, which is no longer needed.

| Change | Why |
|---|---|
| `bundleDependencies` removed from its `package.json` | npm expects these packages inside the folder and otherwise skips them |
| `install-links=true` in `.npmrc` | The harness refuses to run from a link |
| Commands and skill steps removed: edit cases, publish cases, results and bugs, tag or relink work items, open pull requests | They would go around the pull request, and compete with the planned exchange |
| Advice about skips and retries removed from its skills and `hooks/guard.mjs` | It contradicts FR-009 |

Not copied: `node_modules`, images, `docs/archive`, `.github`.

## Order of pull requests

The guards run from `main`, and each repository needs something from the other, so the order matters.

| # | Repository | Author | Content |
|---|---|---|---|
| **1-4** | both | Owner, bot | Done: project, report, checks, first link update |
| **5** | main | Owner | Done (#16): spec without the link, and decision 0005 |
| **12** | main | Owner | This change of the spec: fingerprint, where tests run, harness and cases. Decision 0006 |
| **6** | tests | Owner | `specs/`, without status lines. `update-link.yml` removed, so that no new link update starts. Then the owner deletes the environment `link-update` |
| **7** | main | Owner | Link and `specs/` removed, new paths, check for case changes, risk tiers |
| **8** | tests | Owner | Checks use the new rules, and can be started by hand for a chosen version |
| **13** | main | Owner | Case fingerprint, status in the evidence, bug approval with proof from the test repository |
| **9** | tests | Owner | Our copy of the harness instead of the archive |
| **10** | tests | Bot, started by the owner | The #10824 test with its proof and fingerprint; TC-001 becomes automated |
| **11** | main | Owner | README, technical debt, converge |

The table is in the order of merging. PR 7 must come before the first test: the guards that check it still run from the old `main`, which would not find the case of a new test.

## Complexity Tracking

| Exception | Why needed | Simpler alternative rejected because |
|---|---|---|
| New check in TypeScript instead of Python | It must mask exactly what the outcome reporter masks, and that code is TypeScript | A Python copy would be a second masking to keep equal, and a difference between them could leak a secret |
| `traceability.ts` stays TypeScript | It gets new paths, the rule of one case per test file, and the case fingerprint. It moves to Python in M1b, together with the scripts that share its reader | Moving it now would mix a rewrite of a guard with a change of what it guards, and `publish-bug.ts` would have to move with it |
