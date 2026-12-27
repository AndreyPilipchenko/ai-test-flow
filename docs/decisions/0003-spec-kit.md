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

## Result after five features, 2026-12-28

**Keep it for new parts of the framework, but write less.**

| Measured in the repository | |
|---|---|
| Features | 5: bug approval, root cause agent, test repository, Slack approvals, model configuration |
| Requirements and tasks | 168 requirements, 175 tasks, 3 of them still open |
| Documents | About 46,000 words, for about 8,300 lines of program code and 7,300 lines of tests |
| Changes after the first version | The five specs were changed 25 more times. Slack approvals alone changed 11 times |
| Gaps found by the last step, which compares spec and code | 3: a key left in an unused place, a trial that was missing, and limits that `/stats` did not name |

**What helped**

- The owner decided on behaviour before code existed. Limits, "what if" cases and the owner's own tasks were in one place.
- Numbered requirements connect spec, tasks, tests and trials. After a break, it was clear what was done and what was open.
- The last step found the key that was left behind. No test looked for it.

**What did not help**

- An approved spec did not prevent a wrong direction. Spec 005 said "any provider", and a connection to OpenAI was then written by hand. Only the owner's questions showed that adding any provider should be easy. That work was replaced before it was merged.
- One change touches up to seven documents. The same rule often stands in the spec, the data model, the contract and the tasks. The owner's view after three features still holds: painful, but worth it.
- Most changes to the Slack spec came from using the buttons, not from reading the spec. A trial taught more there than more text.

**What changes from now on**

1. Small changes get no new spec, only a changed requirement in the existing one.
2. The spec starts with the aim in one sentence and one example of how the owner will use it. The owner corrects this first.
3. Data model and contract are written only if another program depends on them.
4. Whatever people see or press is tried early, before the spec is finished in detail.
5. The step that compares spec and code stays, for every feature.

**Not known:** how much time Spec Kit cost, and whether the result would be worse without it. Neither was measured, and no feature was built without it for comparison.
