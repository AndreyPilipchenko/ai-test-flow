# Implementation Plan: Tests and harness

**Branch**: `feature/m1a-one-repository` | **Date**: 2026-12-25 | **Spec**: [spec.md](./spec.md)

## Summary

The test project moves into `automation/` and our copy of the harness into `harness/`. `specs/` stays where it is. The checks of a pull request still run from `main`. A new check keeps case changes and test changes apart, and a fingerprint shows when a test was written for an older case. The harness loses every command that writes to Azure DevOps or Jira.

> **Changed twice on 2026-12-25.** First a submodule linked the test repository, and the bot updated the link. Then specs and tests were to live there without a link. Now there is one repository: [decision 0006](../../decisions/0006-one-repository.md).

## Technical Context

**Language/Version**: TypeScript on Node 24, run directly without a build. Python 3.12, standard library only, for the check of case changes

**Primary Dependencies**: in `automation/` only: Playwright 1.63.0, our harness (from iTestFlow-Harness 5.1.0), `allure-playwright` and `allure-js-commons` 3.13.0, `allure` 3.19.1. Outside it: none new

**Storage**: files. The report is part of the evidence artifact of each run

**Testing**: `node --test` and `unittest` for scripts; real Chatwoot runs for the moved test

**Target Platform**: GitHub-hosted Ubuntu 24.04; the agent container for the harness

**Project Type**: command line scripts, workflows and a Playwright project

**Performance Goals**: a test change needs one pull request

**Constraints**: the repository is public; pull request checks get no secrets

**Scale/Scope**: one owner, one test at first

## Constitution Check

| Principle | Design | Result |
|---|---|---|
| **I. A person decides** | Only the owner merges. Expected results are approved apart from tests | Pass |
| **II. Evidence before claims** | The moved test is proven again. The report must agree with the recorded outcomes | Pass |
| **III. Spec first** | The spec was merged in #12 before the first plan. Each change is merged before the new parts are built | Pass |
| **IV. Test first** | Every refusal gets a test that is seen to fail first. No check in the moved test changes | Pass |
| **V. Smallest change** | Two new scripts. The link, its workflow, its key and the second set of checks are removed. The harness copy changes only where the trial or the protection of cases needs it | Pass |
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
specs/                                  requirements and test cases, unchanged place
automation/                             test project, started here by the harness
├── tests/, src/, resources/            tests, page files, test data
├── playwright.config.ts                settings for writing tests; no report
├── package.json, .npmrc                own dependencies; installs the harness as real files
└── .harness/, CLAUDE.md, AGENTS.md     harness settings and instructions
harness/                                our copy, with its licence and origin
playwright.config.ts                    takes the tests' settings, then sets its own rules
scripts/build-report.ts                 masks, builds and searches the report
scripts/traceability.ts                 calculated status, fingerprint, lost tests
scripts/check_case_changes.py           case and test changes stay apart
scripts/collect-evidence.ts             commit and case status of each run
.github/workflows/pr.yml                all checks
policy/risk-tiers.json                  one policy
```

**Structure Decision**: `automation/` is a separate npm project. At the root, the harness would add its rules and about 50 skill links to the framework's own `CLAUDE.md` and `.claude/`.

## Changes in the harness copy

Tried on 2026-12-25: with the first two, our copy gave the same readiness result as the archive. With all three, 222 of its own tests passed, the same as in the archive.

| Change | Why |
|---|---|
| `bundleDependencies` removed from its `package.json` | npm expects these packages inside the folder and otherwise skips them |
| `install-links=true` in `automation/.npmrc` | The harness refuses to run from a link |
| Cases may be read from `../specs` as well, read-only | It refuses any source outside its project |
| Commands and skill steps removed: edit cases, publish cases, results and bugs, tag or relink work items, open pull requests | They would go around the pull request, and compete with the planned sync |
| Advice about skips and retries removed from skills and `hooks/guard.mjs` | It contradicts FR-009 |

Not copied: `node_modules`, images, `docs/archive`, `.github`.

## Order of pull requests

| # | Author | Content |
|---|---|---|
| **1-5** | Owner, bot | Done: project, report, checks, first link update, spec for two repositories |
| **6** | Owner | This change of the spec, and decision 0006 |
| **7** | Owner | Test project moved in, without the harness. Link removed, check for case changes, one risk policy |
| **8** | Owner | Case fingerprint, status in the evidence, stricter closing of bugs |
| **9** | Owner | Our copy of the harness |
| **10** | Bot, started by the owner | The #10824 test with its proof and fingerprint; TC-001 becomes automated |
| **11** | Owner | README, technical debt, converge |

The archive of 19 MB is never committed here: PR 7 moves the project without it, and PR 9 adds the unpacked copy of about 8 MB.

## Complexity Tracking

| Exception | Why needed | Simpler alternative rejected because |
|---|---|---|
| New check in TypeScript instead of Python | It must mask exactly what the outcome reporter masks, and that code is TypeScript | A Python copy would be a second masking to keep equal, and a difference between them could leak a secret |
| `traceability.ts` stays TypeScript | It gets new paths, the rule of one case per test file, and the case fingerprint. It moves to Python in M1b, together with the scripts that share its reader | Moving it now would mix a rewrite of a guard with a change of what it guards, and `publish-bug.ts` would have to move with it |
