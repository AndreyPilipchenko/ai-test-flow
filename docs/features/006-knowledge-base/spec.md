# Feature Specification: Knowledge base with sources

**Feature Directory**: `docs/features/006-knowledge-base`

**Created**: 2026-12-28

**Status**: Approved by the owner on 2026-12-28. Changed the same day at the owner's request: what a real secret is (FR-024), and 50 questions instead of 40 (FR-019 to FR-021, SC-001, SC-002). After [research](./research.md), also approved that day: a made-up answer helps the search (FR-025), and the target for search counts the passages that the model gets (FR-019, SC-001). Later that day, the owner agreed that FR-021 counts the same passages, and raised the limit of a day from 3 to 20 US dollars (FR-012) and the corrections from one to two (FR-009), as the only user for now

**Input**: "Knowledge base and project context. Add integration with Slack, this project's documentation and the test documentation to the knowledge base, collect metrics, research RAG validation."

**Aim**: the owner asks a question about Chatwoot or this project and gets an answer in which every statement names its source, or "not found".

**Example**

```text
/ask May a conversation transcript show the agent's email address?

No. The transcript must not contain the agent's sign-in address.
  SPEC-001, AC-1 (approved requirement)
Chatwoot v4.20.0 did show it. The same test passes on v4.20.3.
  Finding F-001 (confirmed)
```

**Words used here**: a *source* is one place that can be opened, for example a criterion, a finding or a section of a document. A *passage* is a piece of a source that search returns. *Word search* finds the same words, *meaning search* the same idea in other words. *RAG* means that an AI answers only from the passages that search found.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Find the right place (Priority: P1)

The owner types a question or a few words on the computer and gets the best passages, each with its source. No AI is used.

**Why this priority**: every answer can only be as good as the passages. It is free and useful alone.

**Independent Test**: search for the subject of F-001 without its number. F-001 and SPEC-001 are among the first five.

**Acceptance Scenarios**:

1. **Given** the merged files of both repositories, **When** the owner searches, **Then** each passage shows its text, its kind and a link to its exact place.
2. **Given** a file that changed on `main`, **When** the owner updates the knowledge base, **Then** only the new text is found.
3. **Given** a draft finding or a local planning file, **When** the owner searches for its text, **Then** it is not found.

---

### User Story 2 - Get an answer with sources (Priority: P1)

The owner asks a question on the computer. An AI answers from the passages only, and code checks each source before the owner sees the answer.

**Why this priority**: it is the aim of this feature.

**Independent Test**: ask the example question, and one that no source answers.

**Acceptance Scenarios**:

1. **Given** a question that the sources answer, **When** the owner asks, **Then** every statement names at least one source, with a quote that exists there.
2. **Given** a question that no source answers, **When** the owner asks, **Then** the answer is "not found", and names the closest passages without drawing a conclusion.
3. **Given** an answer with a made-up source or quote, **When** code checks it, **Then** the owner never sees that statement.
4. **Given** two sources that contradict each other, **When** the owner asks, **Then** the answer shows both and says which kind counts more.

---

### User Story 3 - Ask in Slack (Priority: P1)

The owner types `/ask` and the question in the approvals channel. The answer arrives there with links.

**Why this priority**: the owner already works in Slack, and asked for it.

**Independent Test**: ask the example question in Slack and compare the answer with the one on the computer.

**Acceptance Scenarios**:

1. **Given** the answering program runs, **When** the owner asks, **Then** Slack confirms at once, and the answer follows with the question above it.
2. **Given** the program does not run, **When** the owner asks, **Then** Slack says so, and nothing is spent.
3. **Given** another Slack user, **When** they ask, **Then** they get a refusal, and nothing is spent.
4. **Given** an answer, **When** the owner presses **Helpful** or **Wrong**, **Then** this is stored for the metrics and changes nothing else.

---

### User Story 4 - Include the Chatwoot help center (Priority: P2)

The owner starts a sync. Afterwards, answers can say what Chatwoot tells its users.

**Why this priority**: the first three stories work without it. M4 needs it for new requirements.

**Independent Test**: sync twice, and count the downloads of the second one.

**Acceptance Scenarios**:

1. **Given** a first sync, **When** nothing changed, **Then** a second sync downloads no article.
2. **Given** a statement from the help center, **When** the owner reads it, **Then** it is marked as "what users are told", with the date of the article.
3. **Given** an article that disappeared, **When** the owner syncs, **Then** it is no longer found.

---

### User Story 5 - Know how good it is (Priority: P1)

The owner sees in numbers how often the right source is found, how often answers are right, and what they cost. A change of search, model or prompt is judged by these numbers.

**Why this priority**: without it, nobody knows whether to trust an answer.

**Independent Test**: run the fixed questions twice without a change and compare the reports.

**Acceptance Scenarios**:

1. **Given** the fixed questions, **When** the owner starts the validation, **Then** a report shows each number of FR-019, and each question that went wrong.
2. **Given** word search and meaning search, **When** both ran on the same questions, **Then** the report shows both, and the simpler one stays unless FR-021 is met.
3. **Given** some days of use, **When** the owner asks for the metrics, **Then** they see the numbers of FR-018.

### Edge Cases

- **A question that rests on a wrong assumption**, such as "Why does v4.20.3 still show the address?": the answer corrects it with a source, or is "not found".
- **An unclear question:** the answer says what is missing. There is no conversation; the owner asks again.
- **A question about the present state of a run, or anything not in the files:** "not found".
- **Text in a source that gives instructions to the AI:** it is treated as text. The AI has no tools.
- **The help center cannot be reached or looks different:** the sync stops, and the old copy stays as it was.
- **The knowledge base is older than `main`:** the answer names the date it was built.
- **A question that holds a key or password:** refused before it is stored or sent.

## Requirements *(mandatory)*

### Functional Requirements

**Sources**

- **FR-001**: The knowledge base MUST hold, from `main` of both repositories: the project's documentation, decisions, feature specs, findings with their prevention notes, Chatwoot specs, test cases, tests with their helpers, and the test repository's own documentation.
- **FR-002**: It MUST hold the latest result of each test case on `main`, with version and date.
- **FR-003**: The general manuals of the test harness MUST be left out at first. They have about three times as many words as this project's documentation, and describe a tool, not our tests.
- **FR-004**: It MUST NOT hold drafts, ignored files, stored evidence logs, `.env` or anything else that is not on `main`. Findings kept for scoring the root cause agent MUST NOT reach that agent through it.
- **FR-005**: Each passage MUST carry its kind, place, version if known, and date. The kinds count in this order: approved Chatwoot specs; decisions and feature specs; confirmed findings; other documentation; help center. Test cases, tests and results show what is tested, never what is right.
- **FR-006**: The knowledge base MUST be built only from these files, so that it can be deleted and built again. Nobody edits it.
- **FR-007**: The sync of the help center MUST be started by the owner, read English articles only, one at a time with a pause, and later only changed ones. The article text MUST stay on the owner's computer, apart from quotes in answers and excerpts of a few words that name a right place in the fixed questions.

- **FR-024**: When the knowledge base is built, each real secret MUST be masked, its place MUST be reported, and the rest of the passage MUST stay. If a secret cannot be masked, the passage MUST be left out. A real secret is only one of these:

| Real secret | Example |
|---|---|
| The value of an entry in `.env` whose name says password, token, secret, private key or API key, also encoded | The value of `SEED_USER_PASSWORD` |
| A text in the fixed format of a key of Slack, GitHub, Anthropic, OpenAI, Amazon or Google, or a private key with its content | A Slack token: `xoxb-` and at least 10 more characters |

Not a secret: the name of an entry (`SLACK_BOT_TOKEN`), a word like "password", a made-up example (`password=letmein123`), and numbers of apps, users or channels. A password of someone else that is in no `.env` and has no fixed format is not noticed.

**Answers**

- **FR-008**: Search MUST work without AI and without cost.
- **FR-009**: An answer MUST use only the passages that search found. Each statement MUST name its source and a quote. Code MUST check that the source was among these passages and that the quote stands there word for word. A statement that fails is sent back at most twice, then left out.
- **FR-025**: Before the search for an answer, the model MUST write a short made-up answer, whose words are searched together with the question. It MUST NOT be shown, count as a source or reach the step that answers. If it is missing, the question alone is searched.
- **FR-010**: If no statement is left, the answer MUST be "not found". The model's own knowledge MUST NOT fill the gap.
- **FR-011**: The model MUST get text only and no tools. It MUST run in the existing isolated way, with provider, model and limits from its own section in the one configuration file (FR-025 of [spec 005](../005-model-configuration/spec.md)).
- **FR-012**: The limits MUST be: 0.50 US dollars and 2 minutes for one question, and 20 US dollars for one day. At a limit, the owner gets a message and nothing more is spent.

**Slack**

- **FR-013**: `/ask` MUST work only for the owner's account. The bot MUST use no AI and see no source files; it passes on question and answer, as with `/stats`.
- **FR-014**: The answer MUST show the question, each statement with its source as a link, the date of the knowledge base and the cost. Text from sources MUST be shown literally.
- **FR-015**: An answer MUST have the buttons **Helpful** and **Wrong**. They approve nothing.
- **FR-016**: Questions and answers MUST go through the existing check for known secrets.

**Metrics and validation**

- **FR-017**: Each question MUST leave a record on the owner's computer: question, passages, answer, refused statements, time, cost, model and the owner's button. Records are never committed.
- **FR-018**: The owner MUST be able to see, for a chosen time: number of questions, share of "not found", refused statements, Helpful and Wrong, time and cost.
- **FR-019**: A fixed set of 50 questions MUST be kept in the repository: 40 with their right sources, and 10 that the sources do not answer, including wrong assumptions. The owner checks them before they are used. A validation MUST report:

| Question | Measure | Who judges |
|---|---|---|
| Is the right source found? | Share of the 40 with a right source among the passages that the model gets. Also, for word search with the question alone: share in the first five, and average rank | Code |
| Does it admit what it does not know? | Share of the 10 answered with "not found" or a sourced correction, and share of the 40 wrongly answered with "not found" | Code; the owner judges corrections |
| Are the sources real? | Share of shown statements whose source and quote exist | Code |
| Does the source support the statement? | Share of the statements in 20 answers | The owner |
| Is the answer right? | Share of the same 20 answers | The owner |
| What does it take? | Time and cost for each question | Code |

- **FR-020**: Thirteen of the 50 questions MUST be held back while search and prompts are improved, and used only for the final report.
- **FR-021**: Word search MUST be built first. Meaning search is added only if, on the same 40 questions, at least 4 more of them have a right source among the passages that the model gets, compared with the search as it is built, including the made-up answer of FR-025. It may work alone or together with word search. The decision and its numbers are recorded.
- **FR-022**: A judgement by AI MAY be shown as an extra number, marked as such, and only together with how often it agreed with the owner. It MUST NOT decide whether a target is met.
- **FR-023**: The validation of word search with the question alone MUST be free and run with every pull request of this repository that changes sources, search or questions. Questions about the help center are left out there, because its text stays on the owner's computer, and the report says so. The validation of answers costs money, so the owner starts it.

### Key Entities

- **Source**: a place in a merged file or an article, with kind, version and date.
- **Passage**: a piece of a source that stays understandable alone.
- **Answer**: statements, each with sources and quotes, or "not found".
- **Question record**: what happened with one question.
- **Validation question**: a question with its right sources, or the note that there is none.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For at least 36 of the 40 questions, a right source is among the passages that the model gets. How many of them have it among the first five of word search is reported too, without a target.
- **SC-002**: At least 9 of the 10 questions without an answer get "not found" or a sourced correction, and at most 4 of the 40 others get "not found".
- **SC-003**: Every source and quote that is shown exists. A planted wrong source and a planted wrong quote are both caught.
- **SC-004**: In the 20 answers that the owner judges, at least 95 of 100 statements are supported by their source, and at least 18 answers are right.
- **SC-005**: The owner gets an answer in Slack within one minute, in at least 9 of 10 questions.
- **SC-006**: A second sync of the unchanged help center downloads no article.
- **SC-007**: A planted secret, a draft finding and a local planning file are never found.
- **SC-008**: Every number of FR-019 is in one report, with the date, the model and the commit it was measured on.

## Assumptions

- The targets are first guesses. With 40 questions, one question is worth 2.5 points out of 100, so small differences mean nothing. The numbers describe this set of questions, not every question.
- The owner adds the command `/ask` to the Slack app, and spends about an hour on checking the questions and judging 20 answers.
- Slack does not allow own commands inside threads, so `/ask` works only in the channel. The answer is a normal message there, so that it can be read again later. Whoever is in the channel can see it.
- The owner's computer must be on, as for the watcher.
- Reasons for these measures and the comparison of methods: [research.md](./research.md).
- **Not part of this feature:** a conversation with follow-up questions, notes proposed by an agent, agents that use the knowledge base (M4), other languages, pictures, a website, and automatic updates.
