# Feature Specification: Bug approval

**Feature Branch**: `feature/m1a-specs`

**Created**: 2026-12-24

**Status**: Approved by the owner in #9. [Spec 004](../004-slack-approvals/spec.md) moves the approval to Slack; the notes below say what changes once it is built

**Input**: "A person approves the exact text of every bug before it is filed in or closed in Azure DevOps. The owner starts it from main with a finding, an action (file or close) and a test run. It first shows a preview, waits for the owner's approval in GitHub, then writes exactly one item and records a receipt."

**Why**: an AI agent writes the bug text. A bug in the company tracker reaches other people, so nothing may be written there that a person has not read and approved, and anyone must be able to check later who approved what.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - File a bug from an accepted finding (Priority: P1)

The owner has merged a finding whose cause is a product defect. They ask to file it, read the exact text, approve it, and one bug appears in Azure DevOps.

**Why this priority**: this is the step where AI-written text leaves the repository.

**Independent Test**: file one finding and compare the bug with the preview.

**Acceptance Scenarios**:

1. **Given** an accepted finding with a product defect, **When** the owner asks to file it, **Then** they see the exact title and text, the finding, the test run behind it and the affected version, and nothing is written yet.
2. **Given** that preview, **When** the owner approves, **Then** exactly one bug is created with the previewed text and a receipt names its number and the approver.
3. **Given** that preview, **When** the owner rejects it or does not answer, **Then** nothing is written.
4. **Given** a finding that already has a bug, **When** the owner asks to file it again, **Then** no second bug is created and the existing number is shown.
5. **Given** a finding that is not a product defect or fails the finding check, **When** the owner asks to file it, **Then** the request stops before the preview with a reason.

---

### User Story 2 - Close a bug after a passing retest (Priority: P2)

The same test passes on the fixed version. The owner names that run, reads the closing note, approves, and the bug is closed.

**Why this priority**: without proof of the fix, the loop from requirement to closed bug is not complete. It needs Story 1 first.

**Independent Test**: try to close one bug with a failed retest and then with a passing one.

**Acceptance Scenarios**:

1. **Given** a filed bug and a run in which its test case passed on the fixed version, **When** the owner asks to close it and approves the preview, **Then** the bug is closed with a note that names the run and the version, and a receipt is recorded.
2. **Given** a run in which the case did not pass, did not run, or ran on the affected version, **When** the owner asks to close the bug, **Then** the request stops before the preview with a reason.
3. **Given** a bug that is already closed, **When** the owner asks to close it, **Then** nothing is written and the current state is shown.

---

### User Story 3 - Check later who approved what (Priority: P3)

A reviewer who has no access to Azure DevOps wants to know whether a bug was really approved by a person.

**Why this priority**: it turns the approval into evidence. It depends on the receipts from Stories 1 and 2.

**Independent Test**: give a receipt to someone without Azure DevOps access and ask who approved which text, and when.

**Acceptance Scenarios**:

1. **Given** a receipt, **When** the reviewer opens the approval it links to, **Then** the approver, time, action and exact text agree with the receipt.
2. **Given** any receipt or preview, **When** the reviewer reads it, **Then** it contains no password, token or address of the private Azure DevOps project.

---

### Edge Cases

- **The text changes after the preview:** the write stops. A new preview and approval are needed.
- **The connection breaks during the write:** the result is recorded as uncertain. Nothing is retried automatically, because the bug may already exist.
- **The owner asks again after an uncertain result:** if a bug for this finding exists with exactly the approved text, it is recorded as written. If its text differs, the request stops and the owner decides.
- **Two requests at the same time:** the second waits, so that both cannot create the same bug.
- **The test run or its evidence no longer exists:** the request stops before the preview.
- **The run used test code that is not on `main`:** the request stops, because nobody approved that code.
- **The test was written for an older text of its case:** the bug is not closed until the test is reviewed.
- **The agent bot starts a request or tries to approve:** refused.
- **Someone edited the bug in Azure DevOps after filing:** closing keeps their edits. It only adds the note and changes the state.

## Requirements *(mandatory)*

### Functional Requirements

**Before approval**

- **FR-001**: Only the owner MUST be able to start a request, and only from approved content on `main`. Changes when [spec 004](../004-slack-approvals/spec.md) is built: the code still comes from `main`, but the finding may be a draft on a bot branch, and the agent bot may start a request to file a bug or create a task after the owner pressed Continue in Slack. The approval stays with the owner.
- **FR-002**: Each request MUST cover one finding and one action: file or close. Changes when [spec 002](../002-root-cause-agent/spec.md) phase 7 is built: a third action creates an investigation task for a finding whose cause is unknown.
- **FR-003**: Filing MUST require a finding that passes the finding check, names a product defect as a cause, and has not been filed. Changes when [spec 004](../004-slack-approvals/spec.md) is built: the approval to file also accepts the finding, so it needs no merge before.
- **FR-004**: Filing MUST use the test run recorded in the finding's evidence. In that run the finding's test case MUST NOT have passed.
- **FR-005**: Closing MUST require a receipt for the filed bug, and a test run named by the owner in which the same test case passed on the version that the finding names as fixed. Changes when [spec 004](../004-slack-approvals/spec.md) is built: the bug is found by its finding instead of by a merged receipt, and every test that the finding names must have passed. The request warns if another test failed there, see FR-044 of [spec 002](../002-root-cause-agent/spec.md).
- **FR-006**: Every test run used as proof MUST be a run of the test repository, `ai-test-flow-tests`, started by hand on its `main`. If its evidence does not name the same commit, the request MUST stop. Changed on 2026-12-25, see [decision 0006](../../decisions/0006-test-runs-and-case-changes.md).
- **FR-019**: A bug MUST NOT be closed with a run in which its case was outdated, or whose evidence does not say.
- **FR-007**: The preview MUST show the complete text that will be written, the action, the finding, the test run, the version and a fingerprint of the text.
- **FR-008**: If any condition is not met, the request MUST stop before asking for approval and give the reason in plain words.

- **FR-020**: Once built, a task MUST follow the same rules as a bug: exact text, approval, fingerprint, at most one for a finding, read back, receipt. It MUST require a finding whose leading cause is "unknown".

**Approval**

- **FR-009**: Nothing MUST be written to Azure DevOps until the owner approves that one request.
- **FR-010**: The agent bot MUST NOT be able to approve, and administrators MUST NOT be able to skip the approval.
- **FR-011**: The Azure DevOps credential MUST be unavailable until approval is given, and MUST give access to work items only.

**After approval**

- **FR-012**: The write MUST stop if the text no longer matches the fingerprint in the preview.
- **FR-013**: The system MUST look for an existing bug for the finding immediately before filing, and MUST NOT create a second one.
- **FR-014**: One approval MUST lead to at most one change to one bug. The result MUST be read back and compared with the approved text.
- **FR-015**: An unclear result MUST be recorded as uncertain and MUST NOT be retried automatically.
- **FR-016**: Every attempted write MUST produce a receipt with the action, finding, bug number if known, result, approver, approval time, text fingerprint, test run and commit.
- **FR-017**: Previews, receipts and logs MUST NOT contain secrets or the address of the Azure DevOps project.
- **FR-018**: Merging a pull request or writing a commit message MUST NOT change the state of a bug. Wording that would do so MUST be rejected.

### Key Entities

- **Finding**: an accepted root cause record. It names the test case, causes, affected version, fixed version, evidence and exact bug text.
- **Request**: one attempt to file or close the bug of one finding.
- **Preview**: what the owner sees and approves, identified by a fingerprint of its text.
- **Receipt**: the record of an attempted write. Its result is written or uncertain, or not written if the attempt was stopped after approval.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of the bugs written have a receipt that names the owner as approver.
- **SC-002**: In a trial of a rejected request, a changed text and an attempted approval by the bot, zero changes reach Azure DevOps.
- **SC-003**: Asking twice to file the same finding results in exactly one bug.
- **SC-004**: Every filed bug has the same title and text as its preview.
- **SC-005**: A reviewer without Azure DevOps access can name the approver, time and text of a bug within 2 minutes, starting from its receipt.
- **SC-006**: A planted secret appears in no preview, receipt or log.

## Assumptions

- There is one owner, who both starts and approves requests. A second approver is not required.
- An unanswered request expires after GitHub's own limit, without a write.
- A "probable" product defect may be filed if the finding check accepts it. The text must say that the cause is probable.
- One passing retest is enough to close a bug.
- Receipts are produced by the request and added to the repository later, in a reviewed pull request.
- Bugs describe Chatwoot problems that are already public. Possible new vulnerabilities are out of scope and never go through this process.
- Out of scope: closing an investigation task, editing a filed bug, reopening, bulk filing, other trackers, and sending test run status to Azure DevOps.
- The finding format needs three additions: affected version, fixed version and exact bug text.
