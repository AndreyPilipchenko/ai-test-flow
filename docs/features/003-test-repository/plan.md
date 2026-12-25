# Implementation Plan: Test repository

**Branch**: `feature/m1a-test-repository` | **Date**: 2026-12-25 | **Spec**: [spec.md](./spec.md)

## Summary

`ai-test-flow-tests` becomes a Git submodule in the folder of the same name. It holds the tests, their helpers and the harness. This repository keeps everything that judges a run: which settings apply, how results are recorded, how secrets are masked and how the report is built. A test change therefore cannot loosen its own checks. After each merge in the test repository, a workflow lets the bot open or update one pull request here that moves the link.

## Technical Context

**Language/Version**: TypeScript on Node 24, run directly without a build

**Primary Dependencies**: in the test repository only: Playwright 1.63.0, iTestFlow-Harness 5.1.0, `allure-playwright` and `allure-js-commons` 3.13.0, `allure` 3.19.1. In this repository: none new

**Storage**: files. The report is part of the evidence artifact of each run

**Testing**: `node --test` for scripts; real Chatwoot runs for the moved test

**Target Platform**: GitHub-hosted Ubuntu 24.04; the agent container for the harness

**Project Type**: command line scripts, workflows and a Playwright project

**Performance Goals**: link pull request open within five minutes after a merge

**Constraints**: both repositories are public; pull request checks get no secrets

**Scale/Scope**: one owner, one test at first

## Constitution Check

| Principle | Design | Result |
|---|---|---|
| **I. A person decides** | The bot opens the link pull request, as the exception in `CLAUDE.md` allows. Only the owner merges, in both repositories | Pass |
| **II. Evidence before claims** | The moved test is proven again. The report must agree with the recorded outcomes | Pass |
| **III. Spec first** | The spec was merged in #12 before this plan | Pass |
| **IV. Test first** | Every refusal gets a test that is seen to fail first. No check in the moved test changes | Pass |
| **V. Smallest change** | One new script, one shared action, one link workflow. No fork, no server | Pass |
| **Limits: Python for new checks** | `build-report.ts` is TypeScript, because it uses the masking that Playwright's reporter loads | Exception, see below |

Checked again after the design: one exception.

## Project Structure

### Documentation (this feature)

```text
docs/features/003-test-repository/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md
└── contracts/build-report.md, link-update.md
```

### Source Code

```text
ai-test-flow (this repository)
├── ai-test-flow-tests                       the link (submodule)
├── playwright.config.ts                     takes the tests' settings, then sets its own rules
├── scripts/build-report.ts                  masks, builds and searches the report
├── scripts/traceability.ts                  calculated status, lost tests
├── scripts/collect-evidence.ts              records the commits of both repositories
├── .github/actions/test-chatwoot/action.yml start, test, evidence; used by both repositories
├── .github/workflows/pr.yml                 uses the action and compares with main
├── policy/risk-tiers.json, risk-tiers-tests.json
└── agent/as-bot.ts, open-pr.sh              can also work in the test repository

ai-test-flow-tests
├── tests/, src/, resources/                 tests, page files, test data
├── playwright.config.ts                     settings for writing tests; no report
├── .harness/                                harness settings and its release archive
└── .github/workflows/checks.yml, update-link.yml
```

**Structure Decision**: the test repository decides *how to test*, this one decides *what counts as a result*. `tests/` here is removed, because its only file moves.

## Order of pull requests

The guards run from `main`, and each repository needs something from the other, so the order matters.

| # | Repository | Author | Content |
|---|---|---|---|
| **1** | tests | Owner | Project, harness 5.1.0, health check |
| **2** | main | Owner | Link, configuration, report, guards, shared action |
| **3** | tests | Owner | Checks and link workflow. Before it: the `link-update` environment and the bot's key |
| **4** | main | Bot, automatic | First link update; also the first trial of the workflow |
| **5** | tests | Bot, started by the owner | The #10824 test with its proof |
| **6** | main | Bot, automatic | Link update; TC-001 becomes automated |
| **7** | main | Owner | Status lines removed, decision record, README |

Until step 7 the old status lines stay in the file but are ignored. Removing them earlier would fail the guard that still runs from `main`.

## Complexity Tracking

| Exception | Why needed | Simpler alternative rejected because |
|---|---|---|
| New check in TypeScript instead of Python | It must mask exactly what the outcome reporter masks, and that code is TypeScript | A Python copy would be a second masking to keep equal, and a difference between them could leak a secret |
