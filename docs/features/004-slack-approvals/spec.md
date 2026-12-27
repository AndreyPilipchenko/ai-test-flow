# Feature Specification: Approvals in Slack

**Feature Branch**: `feature/004-slack-approvals`

**Created**: 2026-12-26

**Status**: Approved by the owner in #38. Changed on 2026-12-26: messages about failed runs, new buttons, reruns, investigation tasks and `/stats` (User Stories 4 to 6, FR-025 to FR-033). That change was approved in #39. Changed again on 2026-12-26 after the first tests in Slack: folded parts and links (FR-005 to FR-007, FR-034, FR-035), and the button Request changes (User Story 7, FR-036 to FR-041). That change was approved in #41, and User Story 7 is built and was tried with the real model on 2026-12-27. Changed again on 2026-12-26 after the first real bug request: Approve asks once more (FR-042). That change was approved in #42. Changed again on 2026-12-27: a request to close a bug warns about other failed tests and offers Investigate (FR-043). That change was approved in #50. On the same day, the owner renamed the button Keep private to Cancel. It does the same as before. Also on that day, the owner decided that messages name no amount before an analysis, only that it draws additional cost (FR-037, and User Story 4 of spec 002). The limits still apply.

**Input**: "Approving findings, filing and closing bugs, and approving specs and test cases moves from pull request reviews to our own Slack bot. Every approval is a GitHub workflow that waits; the bot only shows it and passes on the owner's answer. Finished records are collected in one shared pull request. Tests, code, rules and workflows stay in pull requests."

**Why**: the first bug, F-001, needed four pull requests. Two of them only copied decisions that the owner had already approved. With several teams and many findings, people would spend their time on pull requests that hold no decision. Reasons and other options: [decision 0007](../../decisions/0007-approvals-outside-git.md).

**Words used here**: the *main repository* is `ai-test-flow`, the *test repository* is `ai-test-flow-tests`. A *waiting step* is a GitHub workflow that has stopped and continues only after an approval. The *watcher* is the program of [spec 002](../002-root-cause-agent/spec.md) that notices failed runs and starts the root cause agent.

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

### User Story 4 - Hear about a failed run and answer in Slack (Priority: P2)

A run failed. The owner reads in Slack what happened: an alert, a known finding, a question or a finished analysis. The buttons under the message are the only thing they need for the next step.

**Why this priority**: it replaces the commands between a failed test and a bug request. It needs the approval of User Story 1 first.

**Independent Test**: give the bot one message of each kind from FR-025 and press each button once.

**Acceptance Scenarios**:

1. **Given** a run after which the application was not healthy, **When** the alert arrives, **Then** it shows the failed tests and the state of the application, and offers only Rerun.
2. **Given** more than three new failures, **When** the owner presses Investigate, **Then** the agent starts. Without a press it never starts.
3. **Given** a finished analysis, **When** the owner presses Continue, **Then** exactly the shown draft is published on a bot branch. For a product defect or an unknown cause, a second message then asks to approve the exact text of the bug or task.
4. **Given** a finished analysis, **When** the owner presses Cancel, **Then** nothing is published, and the draft stays on the owner's computer.
5. **Given** a draft that changed after the message was sent, **When** the owner presses Continue on the old message, **Then** nothing is published.
6. **Given** a request to close a bug that warns about another failed test, **When** the owner presses Investigate, **Then** the agent analyses that failure, and the request still waits for Approve or Reject.
7. **Given** an analysis of several tests, **When** its message arrives, **Then** it names every skipped test with its finding and quote, and every test that was not analysed.

---

### User Story 5 - Run a failed test run again (Priority: P3)

The owner wants to know whether a failure happens every time. They press Rerun. The same tests run again on the same version.

**Why this priority**: it helps with unstable tests and broken environments, but no approval depends on it.

**Independent Test**: let one run fail, wait, then press Rerun.

**Acceptance Scenarios**:

1. **Given** a failed run, **When** nobody presses Rerun, **Then** nothing runs again.
2. **Given** a failed run, **When** the owner presses Rerun, **Then** the same version and the same commit of the tests run once more.
3. **Given** a rerun that passed, **When** its result arrives, **Then** the first failure, its evidence and its finding are unchanged, and the message says that the behaviour is intermittent.
4. **Given** a rerun that passed, **When** the owner asks to close a bug with it, **Then** the request is refused.

---

### User Story 6 - Ask how the agent worked (Priority: P3)

The owner types `/stats` for the last analysis or `/stats F-003` for one finding.

**Why this priority**: useful while the agent is being improved. Nothing else needs it.

**Independent Test**: ask for the last analysis, a known finding and an unknown one.

**Acceptance Scenarios**:

1. **Given** a stored analysis, **When** the owner asks for it, **Then** they see the statistics of spec 002, visible only to them.
2. **Given** an unknown finding or no analysis at all, **When** the owner asks, **Then** the answer says so.
3. **Given** another member of the workspace, **When** they type the command, **Then** they get no statistics.

---

### User Story 7 - Ask for changes instead of only yes or no (Priority: P2)

The owner reads an analysis or the text of a bug or task and is not satisfied. They press **Request changes**, choose what they want and write a note. The agent answers with a new version.

**Why this priority**: without it, the only answer to a small mistake is Reject, and then the owner has to edit files. It needs the watcher of User Story 4.

**Independent Test**: ask for another wording of one bug, then for a new analysis with a hint.

**Acceptance Scenarios**:

1. **Given** a request to file a bug, **When** the owner presses Request changes, **Then** a window offers **Change the text** and **Analyse again**, with a field for a note. Closing the window changes nothing.
2. **Given** a sent note, **When** the request was waiting on GitHub, **Then** it is rejected there first, so that the old text can no longer be approved.
3. **Given** Change the text, **When** the new version arrives, **Then** only the title and text differ. Causes, quotes and confidence are the same.
4. **Given** Analyse again, **When** the new version arrives, **Then** it went through the same checks as the first one, and the message shows the note and what changed.
5. **Given** a note that claims a cause without evidence, **When** the agent analyses again, **Then** the claim is not used as a quote, and the agent may come to another result.
6. **Given** a new version, **When** the owner wants to file it, **Then** they press Continue and Approve again.

---

### Edge Cases

- **The bot is not running:** steps keep waiting and nothing is approved. When the bot starts again, it shows what still waits.
- **The bot restarts:** a decision that was already given is not asked again. An old message that no longer waits says so when pressed.
- **The owner presses a button twice, or presses both:** only the first press counts. The buttons disappear at once, and the message says that it waits for GitHub. They come back only if GitHub gave no clear answer.
- **GitHub does not answer after a press:** the message says that the result is unknown. It never shows "approved" without GitHub's confirmation.
- **The text is too long for one message:** it continues in further messages. The buttons come only after the last part. If it does not fit in ten messages, there are no buttons, and the change is reviewed on GitHub.
- **The text contains something that looks like a button, a link, a mention or Slack formatting:** it is shown as plain text.
- **An unknown workflow, a run from another branch, or one started by someone else waits at the same gate:** the bot rejects nothing and approves nothing. It shows a warning without buttons.
- **The preview shows another text than the one that will be written:** the approval carries the fingerprint of the text that was shown, so the write stops.
- **A finding could be a new, non-public vulnerability:** it goes to no public branch and into no bug. The owner presses Cancel. The private Slack channel does show the analysis, because it is sent before the owner can judge it.
- **The watcher is not running when a button is pressed:** the answer is kept, and the message says that it waits.
- **Publishing after Continue fails:** the message says so. The draft stays on the computer, and the owner can press Continue again.
- **Several requests at once:** each finding has its own request. None cancels another.
- **The owner asks for changes a fourth time:** the button is no longer offered for this finding. The owner can edit the draft or start the agent with the existing command.
- **GitHub does not confirm the rejection after Request changes:** the note is not passed on, and the message says so.
- **The note contains a secret:** it is refused and not stored.
- **The new analysis is cancelled or fails:** the earlier version stays on the computer, and the message offers Continue for it again.
- **Nobody presses Rerun:** the waiting step ends by itself after 30 days. The first run keeps its result.
- **Slack is unavailable for long, or the bot's keys are lost:** the owner puts GitHub's own approval button back in the repository settings.
- **A case is removed together with its test:** this stays a normal pull request, because it deletes a test.

## Requirements *(mandatory)*

### Functional Requirements

**What needs which approval**

- **FR-001**: Filing a bug, closing a bug, creating an investigation task, and merging a pull request that only adds or changes specs and cases MUST be approvable in Slack.
- **FR-002**: Approving the filing of a bug or the creation of a task MUST also accept its finding. No pull request may be needed before filing, creating or closing.
- **FR-003**: Changes to tests, code, rules, workflows and settings, and all deletions, MUST still be reviewed and merged on GitHub.
- **FR-004**: No app may be able to merge in the main repository.

**The message**

- **FR-005**: The message MUST show the complete text that the approval covers, the kind of action, its source and the fingerprint. Text that does not fit MUST NOT be shortened silently. Long parts may be folded. If the exact text is folded, its title MUST say that it has to be opened before approving.
- **FR-006**: For a finding, the message MUST show each cause with its confidence, the quotes for and against, and the remaining doubts, and link the readable page. Each quote MUST link to its line, and the message MUST link every log and evidence file.
- **FR-007**: Text from agents, tests, logs and pull requests MUST be shown as plain text and MUST NOT become a button, link, mention or command. One exception: the number of a criterion, case, spec or finding may link to its text, if the workflow built the address.
- **FR-008**: The bot MUST offer approval buttons only for a waiting step of a known workflow that runs from the main branch and was started by the owner, by the agent bot for a published draft, or by GitHub after a failed run that the owner started. The message MUST name who started it.

- **FR-034**: Where a message mentions a criterion or test case, the same words MUST link to its text.
- **FR-035**: Each request MUST explain what Approve and Reject do for its kind. After a rejection, the message MUST say what happens now:

| Request | After Reject |
|---|---|
| File a bug | No bug is filed. The finding stays a draft, and nothing is deleted |
| Close a bug | The bug stays open, and nobody writes to it |
| Create a task | No task is created. The finding stays a draft with an unknown cause |
| Merge a spec change | Nothing is merged. The pull request stays open |

In each case the owner can start a new request later.

**The approval**

- **FR-042**: Approve MUST ask once more before it counts, in a window of Slack. The question MUST name the action and its source, and say that Slack cannot take it back. Go back MUST change nothing, and the request stays open. Reject does not ask, because the owner can start the request again.
- **FR-043**: A request to close a bug whose retest shows a failure without a finding MUST start with a warning that names the test and its error, and MUST offer **Investigate**. Investigate is an answer to the watcher and not an approval: it starts the root cause agent for the named tests of that run, under the limits of [spec 002](../002-root-cause-agent/spec.md). It MUST NOT approve, reject or change the request, and works once for each run. If the failure was analysed already, the answer names its finding or draft. If the watcher does not run, the message MUST say so, and the button can be pressed again.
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

**Messages about failed runs** (added on 2026-12-26)

- **FR-025**: The bot MUST show the watcher's messages with exactly these buttons:

| Message | Buttons |
|---|---|
| The application was not healthy, or the evidence is missing | Rerun |
| Every failure is known | None |
| More than three new failures | Investigate, Rerun |
| The cost limit was reached and tests are left | Investigate |
| Finished analysis | Continue, Request changes, Cancel, Rerun |

- **FR-026**: Investigate, Continue and Cancel are answers to the watcher, not approvals. The only thing they may change outside the owner's computer is this: Continue publishes exactly the shown draft on a bot branch. The answers MUST be kept in the run record.
- **FR-027**: After Continue, a draft with a product defect MUST lead to a request to file its bug, and a draft with an unknown cause to a request to create its task. Both still need Approve on the exact text. For other causes nothing more is requested.
- **FR-028**: Watcher and bot MUST be separate programs that exchange only files, and treat them as data. The bot MUST NOT have AI, the Claude sign-in or access to Docker. The watcher MUST NOT have the Slack keys or the approval bot's key.
- **FR-029**: The bot MUST choose the buttons by the kind of message. A file MUST NOT be able to add one. FR-005, FR-007, FR-009 and FR-019 apply to these messages too.
- **FR-030**: Each question MUST be answered at most once, also after a restart of either program.

**Reruns**

- **FR-031**: A rerun MUST start only after the owner presses Rerun, use the same version and the same commit of the tests, and need no secrets. It MUST NOT change the first run or its finding, and MUST NOT be accepted for closing a bug.

**Requested changes**

- **FR-036**: Request changes MUST be offered for a finished analysis and for requests to file a bug or create a task. It is not offered for closing a bug, whose text is fixed, or for a spec, which is changed in its pull request.
- **FR-037**: The owner MUST choose between Change the text and Analyse again, and write a note of at most 2,000 characters. The window MUST say that a new version draws additional cost, without an amount, because none is calculated before. FR-009 and FR-019 apply to it.
- **FR-038**: A request that waits on GitHub MUST be rejected there before the note is passed to the watcher.
- **FR-039**: Change the text MUST change only the title and text of the bug or task. Code MUST check that causes, quotes and confidence are unchanged.
- **FR-040**: Analyse again MUST be a full analysis with all checks and limits of spec 002. The note is a hint from the owner. It MUST NOT count as evidence, and MUST NOT loosen a check.
- **FR-041**: Each new version MUST need Continue and Approve again. Earlier versions and notes MUST stay in the run record on the owner's computer and MUST NOT be published. A finding MUST NOT get more than three new versions.

**Statistics and language**

- **FR-032**: `/stats` MUST answer only the owner, visible only to them, with the last analysis or the named finding. If there is none, it MUST say so.
- **FR-033**: Everything the bot writes MUST be in English. Its texts MUST be in one file, so that a translation can be added later.

**Changes to earlier specs**: FR-001, FR-002, FR-003 and FR-005 of [spec 001](../001-bug-approval/spec.md), and FR-004 of [spec 003](../003-test-repository/spec.md). Their other rules stay in force.

### Key Entities

- **Waiting step**: one workflow run that needs one decision.
- **Preview**: the text and facts that a decision covers, with a fingerprint.
- **Decision**: approved or rejected, by whom, when, and for which fingerprint. GitHub keeps it.
- **Draft**: a finding on a bot branch that nobody has accepted yet.
- **Local message**: one file from the watcher that the bot shows, with an answer if it is a question.
- **Records pull request**: finished findings with their receipts and prevention notes.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From failed run to closed bug, a product defect with up to three new failures needs three presses in Slack (Continue, Approve, Approve), each Approve with its question (FR-042), and no pull request of its own. The owner still starts the retest on the fixed version and the request to close. F-001 needed six steps: four pull requests and two approvals.
- **SC-002**: A changed expectation needs one pull request on GitHub, for its test, instead of two.
- **SC-003**: In a trial, each of these changes nothing: another Slack user, a rejected request, a second press, an old message, a changed text, and an unknown waiting step.
- **SC-004**: In a trial, a spec change is merged after approval. The same change with a test, with a deleted file, with a failed check, or with a new commit after the message is not.
- **SC-005**: The bot's GitHub key is refused when it tries to change a file, merge a pull request, or start a workflow.
- **SC-006**: A planted secret and planted Slack formatting appear in no message as a secret, button, link or mention.
- **SC-007**: Someone who sees only GitHub can name the approver, the time and the exact text of a decision within 2 minutes.
- **SC-008**: In a trial, each button of FR-025 does what its message says and nothing else. The same press by another user, or a second press, changes nothing.
- **SC-009**: In a trial, a failed run without a press is not repeated. After a press and a passed rerun, the first failure and its finding are unchanged.

- **SC-010**: In a trial, a reworded bug keeps its causes and quotes, a new analysis shows the note and what changed, and the old text can no longer be approved in either case.

## Assumptions

- There is one owner, who starts requests and approves them. Several approvers and teams come later.
- **This weakens one protection on purpose.** Until now, only the owner's GitHub account could approve. Afterwards, someone who controls the owner's Slack account, or the computer that runs the bot, could approve too. The limits above decide how much harm that could do.
- Programs with full access to the owner's computer, including an AI coding assistant, could read the bot's keys. The same is already true for the owner's GitHub sign-in. The agents of this project run in containers without that access.
- The bot runs on the owner's computer. Running it in the cloud comes later.
- The owner starts a request on GitHub, with a command, or by pressing Continue. For Continue, the watcher publishes the draft and starts the request with the agent bot's existing right to write content.
- GitHub cannot see whether Continue was pressed. An agent that misuses the agent bot could therefore publish a draft and ask for an approval. It still cannot approve, and nothing is written without Approve on the exact text.
- GitHub calls the way an app can answer a waiting step a public preview. A trial before the code decides whether it works here. If it does not, Slack shows the text and links to GitHub's own button.
- If an app cannot merge in the test repository without weakening other protections, User Story 2 is dropped and specs stay in pull requests.
- Drafts on a bot branch are public, as they are in pull requests today.
- Findings stay in Git for now.
- Out of scope: the approval website, questions to an AI in Slack, approvals without a person, starting a retest from Slack, closing investigation tasks, a translated interface, and statistics over many analyses.
