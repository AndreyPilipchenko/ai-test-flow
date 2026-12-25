# Feature Specification: Test repository

**Feature Branch**: `feature/m1a-test-repository-spec`

**Created**: 2026-12-25

**Status**: Draft. Approved when the owner merges the pull request that contains it.

**Input**: "Automated Chatwoot tests, the test harness and the Allure report live in the separate public repository ai-test-flow-tests. ai-test-flow links one exact commit of it, and a pull request that updates the link is opened as soon as a pull request with tests is merged there. Secrets are masked in the raw report data before the report is built, and a report that cannot be masked is deleted. Whether a case is automated is calculated from the tests instead of written by hand. The existing test for bug #10824 moves there with every check kept and is proven again on the fixed version, the buggy version and altered emails."

**Why**: the test harness brings its own rules, tools and dependencies. In its own repository it can improve the tests without touching specs, agents or bug approval. The link keeps the two together: every result can still be traced to the exact test code that produced it.

**Words used here**: the *main repository* is `ai-test-flow`. The *test repository* is `ai-test-flow-tests`. The *link* is the one commit of the test repository that the main repository uses.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Trust the first test in its new home (Priority: P1)

The owner merges the test for bug #10824 into the test repository. It checks everything it checked before the move, and it still finds the bug.

**Why this priority**: a separate repository has no value without a test that can be trusted.

**Independent Test**: run the moved test on the fixed version, on the buggy version, and with altered emails.

**Acceptance Scenarios**:

1. **Given** the fixed version, v4.20.3, **When** the moved test runs twice, **Then** it passes both times.
2. **Given** the buggy version, v4.20.0, **When** the test runs, **Then** it fails because the transcript shows the agent's private address.
3. **Given** the fixed version and a transcript email altered to break one check, **When** the test runs, **Then** it fails at that check. This is repeated for every check on the email.
4. **Given** the test before and after the move, **When** the owner compares them, **Then** no check or expected value was removed or weakened.

---

### User Story 2 - Read a test report that holds no secrets (Priority: P1)

After a run, the owner opens a report with the steps, results and failure details. No password, token or session is in it, so it can be shared.

**Why this priority**: both repositories are public. A leaked secret cannot be taken back.

**Independent Test**: plant known secrets in every place a report can hold text, then search the finished report for them.

**Acceptance Scenarios**:

1. **Given** a run that used passwords and tokens, **When** the report is built, **Then** none of them is in it, including in attachments and packed files.
2. **Given** report data that cannot be masked, **When** the run ends, **Then** that data and any report built from it are deleted, nothing is published, and the run says why.
3. **Given** a failed test, **When** the owner opens the report, **Then** they see the failed step, the expected and the actual value, and the case number.
4. **Given** a failure during sign-in, **When** the report is built, **Then** it contains no picture of the sign-in page.

---

### User Story 3 - Get the link update prepared automatically (Priority: P2)

The owner merges a change in the test repository. The merge itself starts the update, and within minutes the bot opens a pull request in the main repository that moves the link. The owner reviews the result and merges it.

**Why this priority**: it removes routine work. The link could also be updated by hand.

**Independent Test**: merge a small change in the test repository and measure the time until the pull request appears.

**Acceptance Scenarios**:

1. **Given** a merged change in the test repository, **When** five minutes have passed, **Then** one open pull request moves the link to that commit.
2. **Given** that pull request, **When** its checks run, **Then** the linked tests run against Chatwoot, and the result is visible before the merge.
3. **Given** a pull request in the test repository that is open or closed without a merge, **When** it changes, **Then** the link and its pull request stay as they are.
4. **Given** a link update that failed, **When** the owner starts it again by hand, **Then** the pull request appears, and no second one is created.

---

### User Story 4 - See which cases are automated without writing it down (Priority: P2)

The owner adds or removes a test. The project works out by itself which test cases are automated and which are only planned.

**Why this priority**: without it, every link update that adds a test fails, because someone must first edit a status line by hand.

**Independent Test**: add, remove and rename a test, and compare the calculated status each time.

**Acceptance Scenarios**:

1. **Given** a case with a linked test, **When** the status is calculated, **Then** the case is shown as automated.
2. **Given** a case without a test, **When** the status is calculated, **Then** it is shown as planned, and this alone is not an error.
3. **Given** a pull request after which an automated case has no test, **When** the checks run, **Then** they fail and name the case, unless the same pull request also removes the case.
4. **Given** an automated case, **When** the test run gives no result for it, **Then** the checks fail.
5. **Given** an approved test case file, **When** the harness reads it, **Then** it accepts the file as it is, without a changed copy.

---

### Edge Cases

- **A test names a case that does not exist:** the checks of the link update fail and name it.
- **Several changes are merged quickly, or while a link update is open:** the same pull request moves on to the newest commit. There is never a second one, and the link never moves back to an older commit.
- **The link already points to the newest commit:** no pull request is opened.
- **The update cannot be made,** for example because access was refused: the run fails visibly in the test repository, and the previous link stays in use.
- **A test or a pull request tries to read the bot's key:** it cannot. The key is available only to the update that runs after a merge.
- **The linked tests fail against Chatwoot:** the link is not updated until the owner decides. The previous link keeps working.
- **The linked commit cannot be downloaded:** the checks fail with a clear reason. They never pass with zero tests.
- **A run is stopped halfway:** unmasked report data is not published.
- **The masking removes something the reader needs,** such as the private address in bug #10824: made-up addresses stay visible, because they are the evidence.
- **A test change tries to weaken masking or the way results are decided:** the review shows it at the highest risk level.
- **The harness suggests changing the rules of the main repository:** it cannot. It works only in the test repository.

## Requirements *(mandatory)*

### Functional Requirements

**Two repositories**

- **FR-001**: Automated Chatwoot tests, their helper code, and the harness MUST live in the test repository. Specs, test cases, findings, agents, bug approval and the Chatwoot setup MUST stay in the main repository.
- **FR-002**: The main repository MUST use exactly one named commit of the test repository, never "the newest".
- **FR-003**: Every evidence record MUST name the commits of both repositories that produced it.
- **FR-004**: Changes to the test repository MUST reach its main branch only through a pull request merged by the owner.
- **FR-005**: A pull request in the test repository MUST show the result of its tests against Chatwoot before it is merged.
- **FR-006**: Checks on pull requests in either repository MUST NOT need or receive stored secrets.
- **FR-007**: The harness MUST stay at one fixed version, checked against its published checksum, until the owner approves another.

**Moved test**

- **FR-008**: The test for bug #10824 MUST keep every check and expected value it has today, and MUST carry the number of its test case.
- **FR-009**: The test MUST NOT gain skips, retries or longer waiting times through the move.
- **FR-010**: The proof in User Story 1 MUST be run on the moved test, not taken from earlier runs.

**Report**

- **FR-011**: Secrets MUST be masked in the report's source data before the report is built.
- **FR-012**: Masking MUST cover every known password and token of the run, sign-in headers, cookies, values typed into password fields, and fields with secret names, in text, attachments and packed files.
- **FR-013**: Data that cannot be masked MUST be deleted, and no report from it may be published.
- **FR-014**: The finished report MUST be searched for the known secrets before it is published. A match MUST stop publication.
- **FR-015**: Videos MUST NOT be recorded. Pictures may be taken only after a failure, and never of a page where a password is entered.
- **FR-016**: The report MUST NOT decide pass or fail. Its results MUST agree with the recorded outcomes of the same run.

**Link update**

- **FR-017**: A change on the test repository's main branch MUST start the link update at once. The pull request MUST be open within five minutes, without a person starting it.
- **FR-018**: That pull request MUST change only the link, and only the owner may merge it.
- **FR-019**: At most one link update MUST be open at a time, and it MUST point to the newest commit of the test repository's main branch.
- **FR-020**: The bot's key MUST be available only to the link update after a merge. That step MUST NOT run tests or any other code from the merged change except the update itself.
- **FR-021**: The access used for the update MUST be limited to the main repository, to branches and pull requests, and MUST end with the update.
- **FR-022**: The owner MUST be able to start the update again by hand.

**Case status**

- **FR-023**: Whether a case is automated MUST be calculated from the linked tests. Handwritten status lines MUST be removed.
- **FR-024**: The checks MUST fail when a case loses its only test, unless the case is removed in the same pull request.
- **FR-025**: The checks MUST fail when a test names an unknown case, when a test names no case, and when an automated case has no result.

### Key Entities

- **Link**: the exact commit of the test repository in use.
- **Link update**: the pull request that moves the link to a newer commit.
- **Report data**: what the tests record during a run. It may hold secrets until it is masked.
- **Report**: the readable result, built only from masked data.
- **Case status**: automated or planned, calculated from the tests.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The moved test passes 2 of 2 runs on the fixed version and fails for the expected reason on the buggy version. Every altered email is caught at the matching check.
- **SC-002**: None of the planted secrets is found in the finished report or in anything packed inside it. The same search finds them in the unmasked data, which proves that the search works.
- **SC-003**: In a trial where masking fails on purpose, nothing is published.
- **SC-004**: After a merge in the test repository, the owner needs no more than one review and one merge to use the change in the main repository.
- **SC-005**: In three trial merges, two of them shortly after each other, a single open pull request points to the newest commit within five minutes each time. A pull request in the test repository cannot read the bot's key.
- **SC-006**: From any result, a reviewer can find the exact test code and Chatwoot version in under one minute.
- **SC-007**: Each of these is rejected in a trial: a removed test, an unknown case number, a test without a case number, a missing result, and a link that cannot be downloaded.

## Assumptions

- The test repository is public and exists since 2026-12-25, with the same rules on its main branch as the main repository. The owner adds it to the bot's access.
- The merge starts the update through GitHub's own events, so no server is needed. Dependabot was considered and rejected by the owner, because it checks on a schedule instead of reacting to a merge.
- The owner stores the bot's key in the test repository, where only its main branch can use it. The key can act wherever the bot is installed, but the bot cannot merge into a main branch.
- The report is made with Allure. It is kept with the evidence of each run, not on a public website.
- The masking follows the approach of the owner's Dotnet-Playwright-Harness, which masks browser traces. That project has no Allure masking, so this part is new and unproven.
- Masking finds known secrets and typical secret fields. An unknown secret in an unlabelled place can still be missed. This limit is already recorded as TD-001.
- All test data is made up, so names, messages and email addresses may stay visible.
- The harness costs about 7 US dollars for a small case, which is above the limit set in M0. The owner accepts this for the quality of the tests.
- Out of scope: new test cases, a published report website, test history over time, sending results to Azure DevOps, a fork of the harness, and scheduled test runs.
