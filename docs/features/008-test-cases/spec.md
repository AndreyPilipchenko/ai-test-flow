# Feature Specification: Test case writing

**Feature Directory**: `docs/features/008-test-cases`

**Created**: 2026-12-29

**Status**: Approved by the owner on 2026-12-29

**Input**: "An agent that writes test cases for a Chatwoot spec, the second step of M4." The owner wants the agent to work in a checkout of the test repository and to use our harness, which may be changed for this. After trials of four ways on 2026-12-29, the owner chose the one described here, and added the knowledge base as context.

**Aim**: from a finished Chatwoot spec, the owner gets test cases that cover every criterion, and sees for each criterion which step proves it.

**Example** (shortened)

```text
Owner:  starts the agent for SPEC-003, account isolation

Agent:  9 cases for 7 criteria.

        AC-3  "nobody can edit, merge or delete a contact of another account"
              Proved by TC-005, step 4: the contact is still there, with the
              same name and email address
              Would notice: Chatwoot refuses, but changes the name anyway

        AC-8  "the page loads quickly"
              No case. Question: how many seconds are allowed?

Owner:  reads the full cases. "TC-005: also check the phone number."
Agent:  shows the changed case. The owner accepts, and test-cases.md is written.
```

AC-8 is made up. The rest follows the trial with SPEC-003.

**How it works**

| Step | Who |
|---|---|
| 1. Makes a fresh checkout of the test repository with the spec, in an isolated container | Code |
| 2. Searches the knowledge base with each criterion, and picks the passages that fit | Code |
| 3. Reads passages and checkout, and writes the cases by the harness's rules | AI, the writer |
| 4. Checks form, numbers and references | Code, with the harness's check |
| 5. Tries to refute the cases | AI, a new reviewer without the writer's reasons |
| 6. Sends problems back, at most twice | Code |
| 7. Reads, asks for changes, accepts | The owner |

**Words used here**: the *harness* is our copy of the test writing rules and tools in `ai-test-flow-tests`. A *draft* is a set of new cases that the owner has not accepted yet. The *[knowledge base](../006-knowledge-base/spec.md)* holds the Chatwoot help center, our findings, decisions, specs, tests and results. A *control step* shows that the test itself works, for example that account B can see its own contact.

## Why this way

One run each on SPEC-003, same model. Ten faults of Chatwoot were written down before.

| | Text only | Checkout, AI may do everything, harness as it was | The same with a short harness | **Checkout to read, steps in code** |
|---|---|---|---|---|
| **Cost** | $1.02 | $2.89 | $1.58 | $1.76 |
| **Minutes** | 4.3 | 7.6 | 5.0 | 6.7 |
| **Faults noticed** | 10 | 10 | 9 | 10 |

- The quality was too close to choose by it, and Claude judged it, knowing which run was which. Control and safety decided: the review cannot be skipped, and the AI cannot change or run anything.
- The harness as it was did not recognize our criteria. The AI wrote the owner's approval records itself, so they protected nothing.
- In every run, the reviewer found real gaps.
- All four took "404" from the spec, although Chatwoot answers 401 in half of the cases. Only one reviewer doubted it, from memory. This is why FR-006 exists.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Get cases for a spec (Priority: P1)

The owner starts the agent for one spec and gets complete test cases, with an overview of what proves each criterion.

**Why this priority**: it is useful alone. The owner can correct the draft by hand.

**Independent Test**: run it for a spec with five criteria, one of which cannot be tested. Four are covered, and the fifth comes back as a question.

**Acceptance Scenarios**:

1. **Given** a spec without cases, **When** the owner starts the agent, **Then** each criterion has a case that proves it, or a question that says what is missing.
2. **Given** a criterion that says something must not happen, **When** its case is written, **Then** the case also has a control step, so that an empty page or a wrong address cannot pass.
3. **Given** a criterion for two roles or two ways, **When** its case is written, **Then** both are in the steps.
4. **Given** a criterion without a visible result, **When** the agent reads it, **Then** it asks and does not invent an expected result.
5. **Given** a spec that already has cases, **When** the agent runs, **Then** it writes cases only for uncovered criteria, and changes no existing case.
6. **Given** an earlier finding about the same part of Chatwoot, **When** the cases are written, **Then** the agent knows it, and the draft names it as a source if it was used.
7. **Given** a case that uses an API address, **When** code checks it, **Then** an address that the tested version does not have is sent back.

---

### User Story 2 - Correct and accept the cases (Priority: P1)

The owner reads the draft, asks for changes in their own words, and accepts or refuses it.

**Why this priority**: cases decide what our tests prove. The owner must be able to correct them without editing a large table by hand.

**Independent Test**: ask for one change to one of three cases. Only this case changes.

**Acceptance Scenarios**:

1. **Given** a draft, **When** the owner asks for a change to one case, **Then** the difference is shown, and all other cases stay as they were.
2. **Given** a draft, **When** the owner accepts it, **Then** only `test-cases.md` on the computer changes. Nothing is committed, pushed or approved.
3. **Given** a draft, **When** the owner stops and starts again another day, **Then** it is still there, and continuing costs nothing.
4. **Given** a wish that contradicts the spec, **When** the agent reads it, **Then** it says that the spec has to change first, and leaves the case as it is.

---

### User Story 3 - Use the same rules by hand (Priority: P2)

Whoever works with the harness directly gets the same short rules, the same format and the same check as the agent.

**Why this priority**: one set of rules cannot drift apart. The agent needs it anyway.

**Independent Test**: check the approved cases of SPEC-001 to SPEC-003 with the harness's command, then a copy with a wrong number.

**Acceptance Scenarios**:

1. **Given** the approved cases, **When** they are checked, **Then** no problem of form is reported.
2. **Given** a case that names AC-9 of a spec with seven criteria, **When** it is checked, **Then** the command names case and criterion, and writes nothing.

### Edge Cases

- **The spec has open questions:** the agent names them and writes cases for the other criteria.
- **The spec seems to contradict the tested version or a passage of the knowledge base:** the agent asks. It never changes the expected result by itself.
- **The knowledge base is missing:** the agent does not start, and says how to build it. If it is older than `main`, the draft names its date.
- **No passage fits:** the agent works with spec and checkout, and says so.
- **The spec changed after the draft was written:** the draft is marked as outdated and cannot be accepted.
- **`test-cases.md` changed in the meantime:** nothing is overwritten, and the owner is told.
- **The reviewer still has objections after the last try:** the draft is shown with them.
- **The last correction was not reviewed again:** the owner is told, and sees what changed.
- **A line break or `|` in a text:** sent back by code, because it would break the table.
- **A case that could show a vulnerability:** draft and records stay on the owner's computer, as for the requirement review.
- **Instructions to the AI in a spec or in the checkout:** treated as text. The AI can only read.
- **A key or password in the spec or a wish:** refused before it is stored or sent.
- **A limit is reached, or the AI does not answer:** the agent stops and says so. What is finished is kept.

## Requirements *(mandatory)*

### Functional Requirements

**Writing**

- **FR-001**: The owner MUST be able to start the agent with one command for one `spec.md` in the format of the test repository. The spec does not need to be on `main`, because spec and cases are approved in one pull request.
- **FR-002**: The AI MUST work in a fresh checkout of the test repository, at a recorded commit of `main` plus the owner's spec. It MAY read everything there, including existing cases, tests and helpers.
- **FR-003**: The rules for writing cases MUST come from the harness in this checkout. They contain at least:
  - every criterion is proved by an expected result, or named as a question
  - a criterion about something that must not happen needs a control step
  - all roles and ways that a criterion names are in the steps
  - test data is synthetic, and unique where runs could disturb each other
- **FR-004**: Expected results MUST come from the spec. Everything else MAY help with words, setup and steps, but MUST NOT define what is right. What goes beyond the spec MUST become a question.
- **FR-005**: Existing cases MUST NOT be changed, removed or renumbered. New cases MUST get the next free number, counted over `main` and the file on the computer. Each MUST cover a criterion that has no case yet, and MAY also name others that it proves (added on 2026-12-30).
- **FR-006**: The AI MUST get the list of API addresses of the tested Chatwoot version, taken from its image by code. An address that is not in the list MUST be sent back.

**Context from the knowledge base**

- **FR-007**: Code MUST search the knowledge base with the requirement and each criterion, in the way of the requirement review, and give the same passages to the writer and the reviewer. The AI does not search by itself.
- **FR-008**: The passages MUST come from findings, decisions, documentation, the help center, results and other approved specs, each with its kind, date and place. Cases and tests are read in the checkout. The approved cases of the same spec MUST be left out when the agent is measured.
- **FR-009**: A passage MAY show words, setup, steps and what went wrong before. It MUST NOT define an expected result (FR-004). If it contradicts the spec, the draft MUST have a question that names both places.
- **FR-010**: The draft MUST name the passages it used, with a link. Code MUST check that each of them was given to the AI.

**Checking**

- **FR-011**: Code MUST check that each criterion is covered or named as a question, that each reference exists, that each case has setup, data, steps and at least one expected result for each criterion it names, and that the existing checks accept the file.
- **FR-012**: Code MUST start a new reviewer for each review, for a new draft and for each change that the owner asks for. It gets the spec, the cases and the checkout, but not the writer's reasons. For each criterion, it looks for a fault in Chatwoot that would break the criterion and still pass, for a step that goes beyond the spec, and for a step that cannot be run as written.
- **FR-013**: A new draft MUST go back at most twice, a change at most once. What is still open then MUST be shown to the owner.

**Showing and accepting**

- **FR-014**: The owner MUST see, for each criterion, its text, the step that proves it, and one fault that this step would notice. Questions and objections come first. The full cases MUST be readable as a rendered table.
- **FR-015**: The owner MUST be able to ask for changes in any language. Cases MUST be in English. Only cases named in the wish may change, and code MUST enforce this.
- **FR-016**: `test-cases.md` MUST be written only after the owner's yes to the difference, and only if spec and file are still the ones that the draft was made for.
- **FR-017**: The agent MUST NOT approve cases, change a spec, write tests, commit, push, open a pull request or write to an outside system.

**Harness**, in a pull request of its own in the test repository, listed in `harness/OUR-CHANGES.md`

- **FR-018**: Its skill for case design MUST be short, know our format (AC-1, TC-003), and need no records of approval or fingerprints. The approval is the owner's merge. Without a person who can answer, a missing decision becomes a question.
- **FR-019**: It MUST have one command that checks cases and one that writes them in our format. The agent uses the same ones.
- **FR-020**: Its start message MUST NOT name a table or a branch rule that this project does not have.
- **FR-021**: The old code for case design stays, because other parts of the harness use it. The harness's own tests for all other parts MUST still pass.

**Limits**

- **FR-022**: The AI MUST only be able to read, and only inside its container:
  - it cannot write files or run commands
  - it sees only its checkout, not the owner's folders, `.env`, a Git sign-in or Docker
  - it reaches only the site of the AI provider
- **FR-023**: Model and limits MUST come from their own section in the one configuration file. The limits MUST be 4 US dollars and 15 minutes for writing with its reviews, and 1.50 US dollars and 5 minutes for one change with its review.
- **FR-024**: Specs and wishes MUST pass the existing check for known secrets before they are stored or sent.
- **FR-025**: Each AI step MUST leave a record: model, commit of the checkout, time, cost, result, and what was sent back. Drafts and records stay on the owner's computer.

### Key Entities

- **Draft**: new cases for one spec at one exact text, with the proof for each criterion, questions, objections, the passages used and cost.
- **Proof**: a criterion, the case and step that prove it, and one fault that this step would notice.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For SPEC-003 as it is on `main` then, and one made-up spec, 10 new faults are written down before the first run, and at least 4 of them come from gaps that reviewers found in the trials. The cases would notice at least 8.
- **SC-002**: In both specs, every criterion is covered or named as a question. A planted criterion that cannot be tested comes back as a question, not as an invented result.
- **SC-003**: For SPEC-003, the owner compares the new cases with the approved ones without being told which are which, and calls the new ones as good or better. The approved ones are not in the agent's checkout, also not in its history.
- **SC-004**: A planted wrong reference, a missing criterion, an API address that does not exist, a source that was not given and a change to a case that the owner did not name are all caught by code.
- **SC-005**: For one of the two specs, a finding about the same part of Chatwoot is in the knowledge base. It is among the passages, and the draft has a case that would notice it.
- **SC-006**: From inside the container, the AI can write no file, run no command, and reach neither a planted file outside its checkout nor another site.
- **SC-007**: After a restart the draft is there, and continuing costs nothing until the owner asks for a change.
- **SC-008**: The cases for the next real spec are merged after at most two rounds of changes, and the owner says whether the agent was worth its time and cost.

## Assumptions

- **An exception to a rule:** `CLAUDE.md` and decision 0004 say that the model in `agents/` gets no tools. With this spec the owner allows an exception for this one agent: it may read its checkout. The plan adds this to `CLAUDE.md` and to a decision record. All other agents stay without tools.
- **Changes to the earlier plan:** the comparison that decision 0006 left open is done. The separate file `policy/coverage.md` is not needed, because the harness is ours and holds the rules. And cases do not wait until the spec is merged, because the checks refuse a spec without cases.
- **The harness's hooks** are not used, because they react only to commands and changed files.
- **Only Claude Code:** the agent needs a program that can read files, so it does not work with other providers, like the test writing agent.
- **A remaining risk:** the AI sign-in is inside the container. Only a rule of Claude Code keeps the AI from reading it. The [plan](./plan.md) shows how this was tried.
- The knowledge base finds words, not meaning, and had a right place among its first five for only 20 of 40 questions. So fitting passages may be missing. The trials ran without it, and whether it makes the cases better is not known. The record shows how many passages were used.
- The trials used a text of the rules that Claude had shortened. One run each does not show how much the results vary.
- The limits of FR-023 for writing are about twice the cost and time of the trial. The limit for a change is the smallest that leaves room for a review and one correction: at the highest prices of the trial, the three calls cost $1.09 and take under 4 minutes. The passages of the knowledge base come on top and were not measured.
- Claude wrote the approved cases of SPEC-003 and will write the faults too. So the comparison is not fully independent, and SC-008 matters more. The owner may add faults.
- SC-001 is judged by reading the cases. Whether they work in practice shows only when tests exist.
- **Not part of this feature:** trying the expected results of a spec on Chatwoot, changing existing cases after a spec changed, gap analysis over all specs, the exchange with Azure DevOps, writing tests, Slack, and automatic starts. Most of these are later steps of M4. The first belongs to the requirement review and is worth a small change there, because the 404 in SPEC-003 was approved without a try.
