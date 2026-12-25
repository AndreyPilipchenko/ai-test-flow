# Feature Specification: Test repository

**Feature Branch**: `feature/m1a-test-repository-spec`

**Created**: 2026-12-25

**Status**: Approved in #12. Changed on 2026-12-25: specs and cases move too, the link is removed, and the harness becomes our own copy. The change is approved when the owner merges the pull request that contains it. Reasons: [decision 0005](../../decisions/0005-test-repository.md). Changed again on 2026-12-25: case fingerprint (FR-026 to FR-030), where tests run (FR-031 to FR-033), and what the harness may do with cases (FR-034 to FR-036). This change is approved when its pull request is merged. Reasons: [decision 0006](../../decisions/0006-test-runs-and-case-changes.md).

**Input**: "Automated Chatwoot tests, the test harness and the Allure report live in the separate public repository ai-test-flow-tests. ai-test-flow links one exact commit of it, and a pull request that updates the link is opened as soon as a pull request with tests is merged there. Secrets are masked in the raw report data before the report is built, and a report that cannot be masked is deleted. Whether a case is automated is calculated from the tests instead of written by hand. The existing test for bug #10824 moves there with every check kept and is proven again on the fixed version, the buggy version and altered emails."

**Why**: the test harness brings its own rules, tools and dependencies. In its own repository, next to the specs, cases and tests, it can be changed and improved without touching agents, bug approval or the rules that judge a run. Every result still names the exact test code that produced it.

**Words used here**: the *main repository* is `ai-test-flow`. The *test repository* is `ai-test-flow-tests`.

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

### User Story 3 - Change a test or a case in one repository (Priority: P1)

The owner merges a test change in the test repository, and nothing else is needed: the next run uses it. When an expected result changes, the owner first approves the case and then, separately, the test.

**Why this priority**: a second pull request for every test change is routine work without a decision. Approving a case and its test together would let a test change quietly redefine what it proves.

**Independent Test**: merge a small test change and start a run in the test repository. Then open one pull request that changes a case and its test together.

**Acceptance Scenarios**:

1. **Given** a merged change in the test repository, **When** the owner starts a run in the test repository, **Then** it uses that change, and its evidence names the commits of both repositories.
2. **Given** a pull request that changes a case and a test, **When** the checks run, **Then** they fail and name the files that do not belong in it.
3. **Given** a pull request that changes only a case, **When** the checks run, **Then** they pass and list the tests that name the case.
4. **Given** a pull request that removes a case and its test, **When** the checks run, **Then** they pass, unless a finding still names the case.
5. **Given** a pull request that changes a case, a test and the harness, **When** the checks run, **Then** it is still rejected, because the harness has no part in this check.
6. **Given** our harness, **When** it is asked to change or publish a case in Azure DevOps or Jira, **Then** it cannot, because our copy has no such command.
7. **Given** a bug and a passing run on `main` of the test repository, **When** the owner asks to close the bug, **Then** that run is accepted as proof. A run of another branch or repository is not.

---

### User Story 4 - See which cases are automated without writing it down (Priority: P2)

The owner adds or removes a test, or changes a case. The project works out by itself which test cases are automated, which are only planned, and which have a test that was written for an older text.

**Why this priority**: without it, someone must edit a status line by hand for every new test, and the harness cannot read the case file. A test that still checks an old expectation can pass, so without the third status nobody would notice it.

**Independent Test**: add, remove and rename a test, change a case, and compare the calculated status each time.

**Acceptance Scenarios**:

1. **Given** a case with a test, **When** the status is calculated, **Then** the case is shown as automated.
2. **Given** a case without a test, **When** the status is calculated, **Then** it is shown as planned, and this alone is not an error.
3. **Given** a pull request in the test repository after which an automated case has no test, **When** the checks run, **Then** they fail and name the case, unless the same pull request also removes the case.
4. **Given** an automated case, **When** the test run gives no result for it, **Then** the checks fail.
5. **Given** an approved test case file, **When** the harness reads it, **Then** it accepts the file as it is, without a changed copy.
6. **Given** an automated case, **When** its text or one of its criteria changes, **Then** the case is shown as outdated in that pull request and in every later run, and this alone does not fail the checks.
7. **Given** an outdated case, **When** a pull request updates its test and the recorded fingerprint, **Then** the case is shown as automated again.
8. **Given** a run in which an outdated case passed, **When** the owner asks to close a bug with it, **Then** the request stops and gives the reason.

---

### Edge Cases

- **A test file names two cases:** the checks fail. Otherwise one of the cases could never be removed: its test would need a change in the same pull request.
- **A test is weakened without any change to its case:** no check notices it. The fingerprint covers the case, not the test. The owner's review is the protection.
- **A test names a case that does not exist:** the checks of its pull request fail and name it.
- **A new criterion:** the spec and its case arrive in the same pull request, the test in a later one.
- **A case changed, but its test has not followed yet:** the test still checks the old expectation, and may pass. The case's pull request lists the test, and the case is shown as outdated until the test is reviewed.
- **Only a typo was corrected in a case:** the case is outdated too. A pull request that updates only the fingerprint is enough, after the owner has compared the two.
- **Only spaces, line endings or another case changed:** the status stays the same.
- **The test repository cannot be downloaded:** the checks fail with a clear reason. They never pass with zero tests.
- **A change in the main repository breaks the runs in the test repository:** it already ran against Chatwoot in its own pull request, with the newest tests. The evidence of both runs names the commits to compare.
- **A test case is changed in Azure DevOps:** once the exchange exists, the change arrives as a pull request that contains only specs, and follows the same rules as any other case change.
- **An old result must be repeated:** its evidence names both commits, and these are checked out.
- **A run is stopped halfway:** unmasked report data is not published.
- **The masking removes something the reader needs,** such as the private address in bug #10824: made-up addresses stay visible, because they are the evidence.
- **A test change tries to weaken masking or the way results are decided:** their code lives in the main repository, so it cannot edit them. A hostile test could still try to disturb them while it runs; the owner's review is the protection.
- **A pull request changes the workflow that starts the checks:** GitHub runs the changed workflow, so it could leave a check out. The checks cannot prevent this. Such a change is at the highest risk level, and the owner reads it before merging.
- **The harness suggests changing the rules of the main repository:** it cannot. It works only in the test repository.

## Requirements *(mandatory)*

### Functional Requirements

**Two repositories**

- **FR-001**: Chatwoot specs, test cases, automated tests, their helper code and the harness MUST live in the test repository. Findings, agents, bug approval, the Chatwoot setup and the rules that judge a run MUST stay in the main repository.
- **FR-002**: Each run MUST use the newest main branch of the other repository at its start. Nothing there needs to change for that.
- **FR-003**: Every evidence record MUST name the commits of both repositories that produced it.
- **FR-004**: Changes to the test repository MUST reach its main branch only through a pull request merged by the owner. Changes when [spec 004](../004-slack-approvals/spec.md) is built: after the owner's approval in Slack, a workflow may merge a pull request that only adds or changes specs and cases.
- **FR-005**: A pull request in the test repository MUST show the result of its tests against Chatwoot before it is merged.
- **FR-006**: Checks on pull requests in either repository MUST NOT need or receive stored secrets.
- **FR-007**: The harness MUST be our own copy in the test repository. It MUST name the release it came from with its checksum, and keep the original licence. Nothing from outside may change it. Changes to it MUST come in their own pull request, at the highest risk level. The owner's review ensures this; no check does.

**Where tests run**

- **FR-031**: Runs that count as proof MUST run in the test repository, from its main branch, started by the owner for a chosen Chatwoot version.
- **FR-032**: Bug approval and root cause analysis MUST take their evidence from those runs. Bug approval MUST refuse a run from another repository, workflow or branch.
- **FR-033**: The main repository MUST run the tests only in its own pull requests, to try a change to the code that judges a run. Such a run is never proof.

**Harness and test cases**

- **FR-034**: The harness MUST read approved cases directly from the specs, without a copy. It MAY draft new cases locally, but a case counts only after its pull request is merged.
- **FR-035**: Our copy MUST NOT contain commands that create, change or publish test cases, results, bugs or pull requests in Azure DevOps or Jira. It MUST NOT receive a key for them.
- **FR-036**: Instructions in our copy MUST NOT recommend skips, retries or changed expected results.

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

**Changing cases and tests**

- **FR-017**: A merged change in the test repository MUST NOT need a pull request in the main repository. Each test file MUST name exactly one case; a case may have several test files.
- **FR-018**: A pull request that adds, changes or removes a spec or a case MUST NOT add or change any file outside the specs. It may delete files, so that a case can be removed together with its test.
- **FR-019**: Its checks MUST list the changed case files and the tests that name their cases.
- **FR-020**: The check for FR-018 and all rules that judge a pull request MUST come from the main branch of the main repository, so that a change to tests or the harness cannot weaken them. Only the workflow that starts them stays in the test repository, at the highest risk level.
- **FR-021**: The test repository MUST NOT hold a key that can change the main repository. This also applies to the later exchange with Azure DevOps.
- **FR-022**: Checks and runs MUST fail if the test repository cannot be downloaded or contains no specs.

**Case status**

- **FR-023**: Whether a case is automated MUST be calculated from the tests. Handwritten status lines MUST be removed.
- **FR-024**: The checks MUST fail when a case loses its only test, unless the case is removed in the same pull request.
- **FR-025**: The checks MUST fail when a test names an unknown case, when a test names no case, and when an automated case has no result.
- **FR-026**: Each test MUST record the case fingerprint of its case. The checks MUST fail if it is missing or not readable, and MUST show the current one.
- **FR-027**: The case fingerprint MUST change when the case's text or the text of a criterion it covers changes. It MUST NOT change with spaces, line endings, other cases or other criteria.
- **FR-028**: A case whose test records another fingerprint MUST be shown as outdated, with the test, in every check and in the evidence of every run. This alone MUST NOT fail the checks, because the case is approved before its test.
- **FR-029**: A bug MUST NOT be closed with a run in which its case was outdated, or whose evidence does not say.
- **FR-030**: No tool MAY update a recorded fingerprint by itself. It changes only in a pull request that the owner reviews.

### Key Entities

- **Case change**: a pull request that touches a spec or its cases, and otherwise only deletes files.
- **Our harness**: the copy in the test repository, with a note of the release it came from.
- **Report data**: what the tests record during a run. It may hold secrets until it is masked.
- **Report**: the readable result, built only from masked data.
- **Case status**: automated, outdated or planned, calculated from the cases and tests.
- **Case fingerprint**: a short code calculated from a case and the criteria it covers. It is not the fingerprint of a bug text in bug approval.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The moved test passes 2 of 2 runs on the fixed version and fails for the expected reason on the buggy version. Every altered email is caught at the matching check.
- **SC-002**: None of the planted secrets is found in the finished report or in anything packed inside it. The same search finds them in the unmasked data, which proves that the search works.
- **SC-003**: In a trial where masking fails on purpose, nothing is published.
- **SC-004**: After a merge in the test repository, the owner needs no further step before the next run uses the change.
- **SC-005**: In a trial, a pull request that changes a case and a test cannot be merged without the owner's bypass. One that changes only a case, and one that removes a case with its test, pass. The bot's key is no longer in the test repository.
- **SC-006**: From any result, a reviewer can find the exact test code and Chatwoot version in under one minute.
- **SC-007**: Each of these is rejected in a trial: a removed test, an unknown case number, a test without a case number, a missing result, a test file with two cases, a removed case that a finding still names, and a test repository that cannot be downloaded.
- **SC-008**: In a trial, a changed step, a changed expected result and a changed criterion each make the case outdated. A change of spaces and a change of another case do not. Closing a bug with an outdated case is refused.
- **SC-009**: In a trial, bug approval accepts a run from `main` of the test repository and refuses one from another branch and one from the main repository.
- **SC-010**: The harness reads the approved case file as it is, and its own tests pass on our copy. A search of the copy finds no command that writes to Azure DevOps or Jira.

## Assumptions

- The test repository is public and exists since 2026-12-25, with the same rules on its main branch as the main repository. The owner adds it to the bot's access.
- The case fingerprint shows that a test was reviewed after its case changed. It cannot show that the test is right; the owner's review decides that.
- Two approvals for a changed expectation are wanted: first what is expected, then how it is tested.
- The harness release 5.1.0 is MIT licensed, so it may be copied and changed if its licence stays with it.
- The first cut of the harness removes what writes to Azure DevOps and Jira. Other parts that are not needed, such as reading Jira and database support, are removed later in small steps.
- The planned exchange of test cases with Azure DevOps lives and runs in the test repository, next to the cases. The harness cannot do it. It gets its own spec, with these conditions:
  - It is the only part that writes cases to Azure DevOps, and only from the main branch.
  - A change made in Azure DevOps arrives as a pull request with only specs. A removed case may take its test with it.
  - A difference in formatting alone is not a change. Otherwise each exchange could mark tests as outdated.
  - Numbers of removed cases are kept in a file of their own, because the harness reads only case tables in the case files.
  - Its keys are available only to the main branch. No code of the harness or of a test runs next to them.
- Who writes new cases, the harness or an agent of our own, is decided later by comparing both on the same requirement.
- The report is made with Allure. It is kept with the evidence of each run, not on a public website.
- The masking follows the approach of the owner's Dotnet-Playwright-Harness, which masks browser traces. That project has no Allure masking, so this part is new and unproven.
- Masking finds known secrets and typical secret fields. An unknown secret in an unlabelled place can still be missed. This limit is already recorded as TD-001.
- All test data is made up, so names, messages and email addresses may stay visible.
- The harness costs about 7 US dollars for a small case, which is above the limit set in M0. The owner accepts this for the quality of the tests.
- Out of scope: new test cases, a published report website, test history over time, sending cases or results to Azure DevOps, a tool that takes over new harness releases, and scheduled test runs.
