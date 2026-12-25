# Feature Specification: Approvals in Slack

**Feature Branch**: `feature/004-slack-approvals`

**Created**: 2026-12-26

**Status**: Draft. Approved when the owner merges the pull request that contains it

**Input**: "Approving findings, filing and closing bugs, and approving specs and test cases moves from pull request reviews to our own Slack bot. Every approval is a GitHub workflow that waits; the bot only shows it and passes on the owner's answer. Finished records are collected in one shared pull request. Tests, code, rules and workflows stay in pull requests."

**Why**: the first bug, F-001, needed four pull requests. Two of them only copied decisions that the owner had already approved. With several teams and many findings, people would spend their time on pull requests that hold no decision. Reasons and other options: [decision 0007](../../decisions/0007-approvals-outside-git.md).

**Words used here**: the *main repository* is `ai-test-flow`, the *test repository* is `ai-test-flow-tests`. A *waiting step* is a GitHub workflow that has stopped and continues only after an approval.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Approve a bug in Slack (Priority: P1)

A finding draft with a product defect is ready. The owner gets a message with the causes, the quotes and the exact bug text. One press on **Approve** accepts the finding and files the bug. Later, a second message asks whether to close it.

**Why this priority**: it replaces the most frequent reviews, and everything else reuses it.

**Independent Test**: ask to file one draft, reject it, ask again and approve.

**Acceptance Scenarios**:

1. **Given** a finding draft without a pull request, **When** the owner asks to file its bug, **Then** a Slack message shows the causes with their quotes, the exact title and text, the test run, the version and the fingerprint, and nothing is written yet.
2. **Given** that message, **When** the owner presses Approve, **Then** exactly the shown text is filed as one bug, and the message shows the result.
3. **Given** that message, **When** the owner presses Reject, **Then** nothing is written, and the message shows that it was rejected.
4. **Given** that message, **When** another member of the Slack workspace presses a button, **Then** nothing happens except a reply that only the owner may decide.
5. **Given** a filed bug and a passing retest, **When** the owner asks to close it and approves in Slack, **Then** the bug is closed, without a pull request for its receipt.
6. **Given** a draft that changed after the message was sent, **When** the owner approves the old message, **Then** nothing is written.

---

### User Story 2 - Approve a spec or test cases in Slack (Priority: P2)

A pull request in the test repository changes only specs or cases. The owner reads the change in Slack and approves. The change is merged without opening GitHub.

**Why this priority**: it removes one of the two reviews for every new or changed expectation. It gives an app the right to merge, so it comes after the first story has proven the approval step.

**Independent Test**: approve one small spec change in Slack. Then try the same with a change that also touches a test.

**Acceptance Scenarios**:

1. **Given** a pull request that adds or changes only specs and cases and whose checks passed, **When** the owner asks for approval, **Then** Slack shows every added and removed line and the tests that name a changed case.
2. **Given** that message, **When** the owner approves, **Then** exactly the shown commit is merged, and the merge names the approval.
3. **Given** a pull request that also touches any other file, deletes a file, or has a failed or unfinished check, **When** the owner asks for approval, **Then** the request stops before the message and gives the reason.
4. **Given** that message, **When** a new commit arrives before the owner approves, **Then** nothing is merged.
5. **Given** that message, **When** the same spec changes on the main branch before the owner approves, **Then** nothing is merged.

---

### User Story 3 - Merge finished records together (Priority: P3)

Once a week, or whenever they like, the owner starts one command. It collects all finished findings, their receipts and prevention notes in one pull request.

**Why this priority**: the records are needed for later checks, but none of them is urgent.

**Independent Test**: collect two finished findings and one without a product defect.

**Acceptance Scenarios**:

1. **Given** several finished findings, **When** the owner starts the command, **Then** one pull request contains all of them with their receipts, and lists which decisions were already approved and which are new.
2. **Given** a finding without a product defect, **When** it is collected, **Then** it is listed as not yet approved, because no bug approval covered it.
3. **Given** a receipt that will expire within 14 days, **When** the command runs, **Then** it warns and names it.
4. **Given** a receipt that has already expired, **When** the command runs, **Then** it names the finding and does not mark its bug as filed or closed.

---

### Edge Cases

- **The bot is not running:** steps keep waiting and nothing is approved. When the bot starts again, it shows what still waits.
- **The bot restarts:** a decision that was already given is not asked again. An old message that no longer waits says so when pressed.
- **The owner presses a button twice, or presses both:** only the first press counts.
- **GitHub does not answer after a press:** the message says that the result is unknown. It never shows "approved" without GitHub's confirmation.
- **The text is too long for one message:** it continues in further messages. The buttons come only after the last part. If it does not fit in ten messages, there are no buttons, and the change is reviewed on GitHub.
- **The text contains something that looks like a button, a link, a mention or Slack formatting:** it is shown as plain text.
- **An unknown workflow, a run from another branch, or one started by someone else waits at the same gate:** the bot rejects nothing and approves nothing. It shows a warning without buttons.
- **The preview shows another text than the one that will be written:** the approval carries the fingerprint of the text that was shown, so the write stops.
- **A finding could be a new, non-public vulnerability:** it goes neither to a public branch nor to Slack.
- **Slack is unavailable for long, or the bot's keys are lost:** the owner puts GitHub's own approval button back in the repository settings.
- **A case is removed together with its test:** this stays a normal pull request, because it deletes a test.

## Requirements *(mandatory)*

### Functional Requirements

**What needs which approval**

- **FR-001**: Filing a bug, closing a bug, and merging a pull request that only adds or changes specs and cases MUST be approvable in Slack.
- **FR-002**: Approving the filing of a bug MUST also accept its finding. No pull request may be needed before filing or closing.
- **FR-003**: Changes to tests, code, rules, workflows and settings, and all deletions, MUST still be reviewed and merged on GitHub.
- **FR-004**: No app may be able to merge in the main repository.

**The message**

- **FR-005**: The message MUST show the complete text that the approval covers, the kind of action, its source and the fingerprint. Text that does not fit MUST NOT be shortened silently.
- **FR-006**: For a finding, the message MUST show each cause with its confidence, the quotes for and against, and the remaining doubts, and link the readable page.
- **FR-007**: Text from agents, tests, logs and pull requests MUST be shown as plain text and MUST NOT become a button, link, mention or command.
- **FR-008**: The bot MUST offer buttons only for a waiting step of a known workflow that the owner started from the main branch.

**The approval**

- **FR-009**: The bot MUST accept a decision only from the owner's Slack account, compared by its fixed ID and not by its name.
- **FR-010**: The approval MUST be recorded by GitHub, with the fingerprint that the bot calculated from the text it showed.
- **FR-011**: Before it changes anything, the waiting workflow MUST calculate the fingerprint again and stop if it differs from the approved one.
- **FR-012**: Each approval MUST cover one step and MUST work only once.
- **FR-013**: The bot MUST NOT decide anything itself, use AI, or approve after a waiting time.
- **FR-014**: The workflow MUST check before each change that the gate still has this bot as its only approver, allows only the main branch, and cannot be skipped by administrators.

**Limits of the keys**

- **FR-015**: The bot's GitHub access MUST be limited to reading workflow runs and answering waiting steps. It MUST NOT be able to change content, merge, or read secrets.
- **FR-016**: Agents MUST NOT receive the bot's keys. The agents' own GitHub access MUST NOT be able to answer a waiting step.
- **FR-017**: The key that merges specs MUST be available only after approval, only to a workflow on the main branch of the test repository.
- **FR-018**: That workflow MUST merge only the approved commit, only after its checks passed, and only if it adds or changes nothing except spec documents.
- **FR-019**: Slack messages, logs and receipts MUST NOT contain secrets or the address of the Azure DevOps project.

**Drafts and records**

- **FR-020**: A finding draft MUST be read as data only. All code and rules MUST come from the main branch.
- **FR-021**: A draft MUST be refused if its branch changes anything outside its own finding folder, or if the folder contains anything except ordinary files.
- **FR-022**: Before closing, the bug MUST be found by its finding. If there is not exactly one, nothing is written.
- **FR-023**: One command, started by the owner, MUST collect finished findings and receipts in one pull request.
- **FR-024**: Results and finished tasks MUST go into the next pull request that is needed anyway, not into one of their own.

**Changes to earlier specs**: FR-001, FR-003 and FR-005 of [spec 001](../001-bug-approval/spec.md), and FR-004 of [spec 003](../003-test-repository/spec.md). Their other rules stay in force.

### Key Entities

- **Waiting step**: one workflow run that needs one decision.
- **Preview**: the text and facts that a decision covers, with a fingerprint.
- **Decision**: approved or rejected, by whom, when, and for which fingerprint. GitHub keeps it.
- **Draft**: a finding on a bot branch that nobody has accepted yet.
- **Records pull request**: finished findings with their receipts and prevention notes.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From draft to closed bug, a product defect needs two decisions and no pull request of its own. F-001 needed six steps: four pull requests and two approvals.
- **SC-002**: A changed expectation needs one pull request on GitHub, for its test, instead of two.
- **SC-003**: In a trial, each of these changes nothing: another Slack user, a rejected request, a second press, an old message, a changed text, and an unknown waiting step.
- **SC-004**: In a trial, a spec change is merged after approval. The same change with a test, with a deleted file, with a failed check, or with a new commit after the message is not.
- **SC-005**: The bot's GitHub key is refused when it tries to change a file, merge a pull request, or start a workflow.
- **SC-006**: A planted secret and planted Slack formatting appear in no message as a secret, button, link or mention.
- **SC-007**: Someone who sees only GitHub can name the approver, the time and the exact text of a decision within 2 minutes.

## Assumptions

- There is one owner, who starts requests and approves them. Several approvers and teams come later.
- **This weakens one protection on purpose.** Until now, only the owner's GitHub account could approve. Afterwards, someone who controls the owner's Slack account, or the computer that runs the bot, could approve too. The limits above decide how much harm that could do.
- Programs with full access to the owner's computer, including an AI coding assistant, could read the bot's keys. The same is already true for the owner's GitHub sign-in. The agents of this project run in containers without that access.
- The bot runs on the owner's computer. Running it in the cloud comes later.
- The owner starts a request on GitHub or with a command. Starting requests from Slack is out of scope.
- GitHub calls the way an app can answer a waiting step a public preview. A trial before the code decides whether it works here. If it does not, Slack shows the text and links to GitHub's own button.
- If an app cannot merge in the test repository without weakening other protections, User Story 2 is dropped and specs stay in pull requests.
- Drafts on a bot branch are public, as they are in pull requests today.
- Findings stay in Git for now.
- Out of scope: the approval website, questions to an AI in Slack, approvals without a person, and one finding for many failed tests with the same cause.
