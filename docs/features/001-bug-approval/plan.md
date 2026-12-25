# Implementation Plan: Bug approval

**Branch**: `feature/m1a-bug-approval` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

## Summary

A manually started workflow shows the exact bug text, waits at a GitHub environment for the owner, then files or closes one bug in Azure DevOps and keeps a receipt. One script holds all rules, so they can be tested without GitHub or Azure DevOps. The pull request checks (`pr.yml`) arrive in the same change, because filing and closing need test runs from `main`.

## Technical Context

**Language/Version**: TypeScript on Node 24, run directly without a build

**Primary Dependencies**: none new. GitHub CLI, already on the runner, downloads the evidence

**Storage**: files in `findings/`; receipts are workflow artifacts until a pull request adds them

**Testing**: `node --test`, with a local HTTP server standing in for GitHub and Azure DevOps

**Target Platform**: GitHub-hosted Ubuntu 24.04 runner

**Project Type**: command line script and workflows

**Performance Goals**: none; a person is the slowest step

**Constraints**: public logs; the Azure DevOps credential exists only in the approved job

**Scale/Scope**: one owner, one bug at a time

## Constitution Check

| Principle | Design | Result |
|---|---|---|
| **I. A person decides** | The write job waits for the environment. The script also checks that the gate is still strict and that the owner approved | Pass |
| **II. Evidence before claims** | Evidence in the finding must equal the evidence of the real test run | Pass |
| **III. Spec first** | The spec was merged in #9 before this plan | Pass |
| **IV. Test first** | Each refusal has a test that is seen to fail first | Pass |
| **V. Smallest change** | One script, two small workflows, no dependency | Pass |

Checked again after the design: no exceptions needed.

## Project Structure

### Documentation (this feature)

```text
docs/features/001-bug-approval/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md
└── contracts/publish-command.md
```

### Source Code (repository root)

```text
.github/workflows/publish.yml         preview, approval, write
.github/workflows/pr.yml              checks and Chatwoot tests of pull requests, never proof
.github/workflows/pr-text.yml         rejects wording that changes a bug's state
scripts/publish-bug.ts                all rules for preview and write
scripts/check-work-item-links.ts      wording check
scripts/check-finding.ts              versions and bug text added
```

**Structure Decision**: follows the existing layout: one script per job in `scripts/`, with its test next to it.

## Also in this pull request

From the M1a plan, not from this spec: captured email for the agent container, `agent/open-pr.sh`, and removal of the M0 trial workflow and script, which `pr.yml` replaces.
