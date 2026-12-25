# 0003: Spec Kit for building the framework

- **Date:** 2026-12-24
- **Status:** accepted when this pull request is merged

## Decision

New parts of the framework are built with [Spec Kit](https://github.com/github/spec-kit) v1.5.1: spec, plan, tasks, implement, converge. A person approves each spec before code is written.

| | Framework parts | Chatwoot requirements |
|---|---|---|
| **Folder** | `docs/features/` | `specs/` |
| **Format** | Spec Kit | Our own, checked by `traceability.ts` |
| **Leads to** | Code and its tests | Test cases, tests, findings and bugs |

## Why

- The project called itself spec-driven, but its own code had no specs.
- Spec Kit does not cover test evidence, root causes or bug approval, so Chatwoot requirements keep a format made for that chain.

## How it was added

- Pinned to commit `76b80b5f439b7413978c2b28c752a09f92918b3e`, with the Claude integration and shell scripts:

  ```sh
  uvx --from git+https://github.com/github/spec-kit.git@76b80b5f439b7413978c2b28c752a09f92918b3e \
    specify init --here --force --non-interactive --integration claude --script sh
  ```

- It added files only. It changed no existing file and created no branch or commit.
- Its optional Git extension is not installed, because a person makes the commits.
- `.specify/memory/constitution.md` was then written from `CLAUDE.md`, which wins if they disagree.

## Limits

- **Work before this decision has no spec.** The core checks in pull request #6 came from a plan and were written test first. No spec is added afterwards, because that would suggest it came first.
- The full Spec Kit flow has not been used here yet. The first use is the bug approval workflow. Its result, including the extra effort, will be recorded.
- Its implement step may add lines to ignore files. Review those changes.

## Result after three features, 2026-12-25

**Keep it.** The owner's view after bug approval, the root cause agent and the test repository:
- It helps to understand the design, and keeps it next to the code.
- Changing a design is painful, because several documents must follow, but worth it.

The extra time was not measured.
