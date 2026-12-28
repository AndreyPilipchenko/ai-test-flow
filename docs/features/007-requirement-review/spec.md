# Feature Specification: Requirement review

**Feature Directory**: `docs/features/007-requirement-review`

**Created**: 2026-12-28

**Status**: Approved by the owner on 2026-12-28

**Input**: "Requirement review, the first step of M4. Before the owner approves a Chatwoot spec, an agent lists its gaps, conflicts and untestable points, each with its source, and suggests new wording from the owner's answers." The owner confirmed the aim, the input, the place, the saved answers and the limits on 2026-12-28.

**Aim**: before the owner approves a Chatwoot spec, they see its gaps, conflicts and untestable points, each with its source, and get new wording from their own answers.

**Example** (made up)

```text
Owner:  reviews the draft "Account A cannot read or change account B's contacts"

1. Clarification needed: "change" does not say if deleting and merging count.
   Draft, AC-2: "cannot change a contact of account B"
2. Testability concern: no expected result. Should the API refuse, or say
   "not found"?
   Draft, AC-1: "cannot read a contact of account B"
3. Conflict: the draft treats all users alike, the help center gives
   administrators other rights.
   Draft, Requirement, and help center, article on roles

Owner:  1: yes, both.   2: "not found".   3: leave open.
Agent:  shows the changed lines. The owner accepts them, edits the rest and
        approves the spec as usual.
```

**Words used here**: a *draft* is a Chatwoot spec that the owner wrote and has not approved yet. A *point* is one gap, conflict or untestable statement that the agent found. A *review* is one draft with its points, answers and suggested wording.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See what is wrong with a draft (Priority: P1)

The owner starts a review of a draft on the computer and gets a short list of points, the most important first.

**Why this priority**: it is useful alone. The owner can correct the draft by hand.

**Independent Test**: review a draft with one planted gap, one planted conflict and one statement that cannot be tested. All three are listed.

**Acceptance Scenarios**:

1. **Given** a draft with a gap, **When** the owner starts a review, **Then** the point quotes the unclear text and asks one question that can be answered in a sentence.
2. **Given** a draft that contradicts an approved spec, **When** it is reviewed, **Then** the point quotes both places and does not decide which one is right.
3. **Given** a criterion without a visible result, **When** it is reviewed, **Then** the point says what a test could not decide.
4. **Given** a draft without problems, **When** it is reviewed, **Then** the result is "no points found", and says that this does not prove the draft complete.
5. **Given** a point with a made-up quote, **When** code checks it, **Then** the owner never sees that point.

---

### User Story 2 - Answer now or another day (Priority: P1)

The owner answers the points in any order, stops when they like, and continues later.

**Why this priority**: some answers need thought or a look at Chatwoot. Without saved answers, every review would have to be finished at once.

**Independent Test**: answer one of three points, close everything, restart the computer and continue with the second.

**Acceptance Scenarios**:

1. **Given** three points, **When** the owner answers one and stops, **Then** the next start shows this answer and the two open points, and costs nothing.
2. **Given** a point, **When** the owner chooses **leave open**, **Then** it goes into the section "Open questions" of the suggested spec.
3. **Given** a point, **When** the owner chooses **not a problem**, **Then** it changes nothing and is not raised again for the same text.
4. **Given** a draft that changed since the review, **When** the owner continues, **Then** they are told so, and points whose quoted text is gone are marked as outdated.

---

### User Story 3 - Get new wording (Priority: P1)

After the answers, the agent suggests the changed lines of the draft. The owner sees the difference and accepts or refuses it.

**Why this priority**: it completes the aim. An answer that never reaches the spec is lost.

**Independent Test**: answer all points of a draft and compare the suggestion with the answers.

**Acceptance Scenarios**:

1. **Given** answered points, **When** the owner asks for the wording, **Then** each changed line names the answer it comes from, and all other lines stay as they were.
2. **Given** a suggestion, **When** the owner accepts it, **Then** only the draft on the computer changes. Nothing is committed, pushed or approved.
3. **Given** a suggestion, **When** the owner refuses it, **Then** the draft stays untouched, and the answers are kept.
4. **Given** a suggestion that adds something no answer says, **When** code or the owner finds it, **Then** it is not written to the draft.

### Edge Cases

- **A file that is not a spec in our format, or an empty one:** refused before the AI is used, with the reason.
- **A rough idea instead of a draft:** refused. The agent does not invent requirements.
- **A change to an approved spec:** the old version of the same spec is no conflict. Points are about the new text.
- **The knowledge base is missing or older than `main`:** the review names its date. Without it, there is no review, because conflicts would be missed without a word.
- **The help center disagrees with the draft:** a question to the owner, never automatically an error. The articles describe the newest Chatwoot, not the tested version.
- **An answer that contradicts another answer or an approved spec:** shown as a new point instead of new wording.
- **Instructions to the AI in the draft or a source:** treated as text. The AI has no tools.
- **A key or password in the draft or an answer:** refused before it is stored or sent.
- **A limit is reached, or the AI does not answer:** the review stops and says so. Points and answers so far are kept.

## Requirements *(mandatory)*

### Functional Requirements

**Review**

- **FR-001**: The owner MUST be able to review one draft with one command on the computer. The draft MUST be a `spec.md` in the format of the test repository, and does not need to be on `main`.
- **FR-002**: Each point MUST have one of three kinds:

| Kind | Meaning | Needs |
|---|---|---|
| **Conflict** | Two statements cannot both be true | A quote from the draft, and one from the other place |
| **Clarification needed** | Two readers could understand the text differently, or a needed rule is missing | A quote of the text that leaves it open |
| **Testability concern** | A test could not decide whether the criterion is met | A quote of the criterion |

- **FR-003**: Each point MUST say in at most three sentences what the problem is and ask one question. It MAY offer possible answers, but MUST NOT present one as decided.
- **FR-004**: Code MUST check that each quote stands word for word in the named place, and that this place was given to the AI. A point that fails is sent back at most twice, then left out. The owner sees how many were left out.
- **FR-005**: Points with the same cause MUST be shown as one. At most 10 points are shown, the most important first, and the number of further ones is named.
- **FR-006**: The draft MUST be compared with passages of the [knowledge base](../006-knowledge-base/spec.md), with the order of its kinds. Test cases, tests and results MUST NOT count as a requirement.

**Answers**

- **FR-007**: For each point, the owner MUST be able to give an answer, choose **leave open** or choose **not a problem**, and change this until the wording is accepted.
- **FR-008**: Points, answers and suggestions MUST be saved after each step, on the owner's computer only. Continuing a review MUST NOT repeat paid steps.
- **FR-009**: The owner MAY answer in any language. Everything written to the draft MUST be in English.

**Wording**

- **FR-010**: A suggestion MUST change only lines that an answer needs, and MUST name the answer for each. A line that no answer explains MUST be left out by code.
- **FR-011**: An answer that sets expected behavior MUST appear in the section "Sources" of the spec as the owner's decision, with its date.
- **FR-012**: The suggested spec MUST pass the existing check of format and links for specs. Missing test cases are no error at this point.
- **FR-013**: The owner MUST see the difference before anything is written. The draft MUST change only after their yes, and only if it is still the text that was reviewed.

**Limits**

- **FR-014**: The agent MUST NOT approve a spec, write test cases, commit, push, open a pull request or write to an outside system. The way of approval stays as it is, and does not require a review.
- **FR-015**: The AI MUST get text only and no tools, in the existing isolated way. Provider, model and limits MUST come from their own section in the one configuration file.
- **FR-016**: The limits MUST be 1 US dollar and 5 minutes for finding the points, and the same for one suggestion of wording.
- **FR-017**: Draft and answers MUST pass the existing check for known secrets before they are stored or sent.
- **FR-018**: Each AI step MUST leave a record: model, version of the instructions, time, cost, result, and points left out. The owner's choice for each point is part of it.

### Key Entities

- **Review**: a draft at one exact text, with its points, answers, suggestions and cost.
- **Point**: kind, problem, question, quotes with their places, and its state: open, answered, left open, not a problem, or outdated.
- **Suggestion**: changed lines, each with the answer behind it, and whether the owner accepted it.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In five example drafts with 10 planted problems, written down before the first run, at least 8 are found, and at least one of each kind.
- **SC-002**: A sixth example, a draft that must be refused, is refused without cost.
- **SC-003**: The owner calls at least 7 of 10 shown points useful, counted over the example drafts and the first real one.
- **SC-004**: Every quote that is shown exists. A planted wrong quote and a planted wrong place are both caught.
- **SC-005**: After a restart, all answers are there, and continuing costs nothing until the owner asks for new wording.
- **SC-006**: In all examples, no line changes without an answer behind it. A planted extra line is caught.
- **SC-007**: The owner's first real draft goes from review to an approved spec, and the owner says whether the review was worth its time and cost.

## Assumptions

- The limits of FR-016 and the targets are first guesses. Ten planted problems show whether it works, not how good it is in general.
- The person who plants the problems knows the answers, so the examples are easier than real drafts. SC-007 matters more.
- SC-007 uses the draft about account isolation (M1b) or any other new requirement that the owner writes.
- The examples stay out of the knowledge base, so that the agent cannot look up the planted problems.
- A draft may describe a possible vulnerability. Reviews therefore stay on the owner's computer and are never committed.
- **Not part of this feature:** Slack, writing a spec from an idea, test cases and coverage (the next steps of M4), notes for the knowledge base, reviews of the framework's own specs, and automatic starts.
