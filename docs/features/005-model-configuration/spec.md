# Feature Specification: One model configuration for all agents

**Feature Branch**: `feature/005-model-configuration`

**Created**: 2026-12-27

**Status**: Approved in #67. Changed on 2026-12-27: any supported provider can be plugged in with entries in the file; approved by the owner on the same day

**Input**: "Agents should be able to run on any model from any provider. All agents read provider, model, thinking level and limits from one single configuration file. OpenAI is the example of a second provider." Later the same day: "The aim is to make plugging in any supported model easy, not just Anthropic or OpenAI."

**Why**: today the model and the limits are written in the code of the agents, in several places, and only Claude can be used. A team that uses this project may have a contract with another provider, or want to compare models. Changing either should be one reviewed line, not a change of the program.

**Words used here**: a *provider* is the company or program that runs the AI model, for example OpenAI or Google. *Claude Code* is the provider that uses the owner's Claude sign-in; Claude with a key is another provider. A *supported* provider is one that the chosen library can call with one key at one site. The *thinking level* says how much a model may think before it answers. The *configuration file* is the one file of this spec. An *analysis* is one full run of the root cause agent for one failed test; a *run* may hold several.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Change model and limits in one place (Priority: P1)

The owner wants the agents to use another model, think less, or spend at most 1 dollar for an analysis. They change one line in one file. Every agent uses the new value from its next start on.

**Why this priority**: it is useful with the present provider alone, and the other stories need it.

**Independent Test**: change each value once and start an agent with a stand-in model that costs nothing. Its record shows the new value.

**Acceptance Scenarios**:

1. **Given** the configuration file, **When** the owner opens it, **Then** they see provider, model, thinking level and every limit of every agent, and nowhere else is a second value that could win.
2. **Given** a changed value, **When** an agent starts, **Then** it uses this value, and its record names it.
3. **Given** a file with the values used today, **When** the root cause agent runs, **Then** it behaves as before this change.
4. **Given** a changed value of one agent, **When** the agents start, **Then** this agent uses it, and all other agents keep their values.

---

### User Story 2 - Run an agent with another provider (Priority: P1)

The owner enters an OpenAI key, names provider and model in the file, and the root cause agent analyses a failed test with it. Evidence, checks, draft and Slack messages stay the same.

**Why this priority**: it is the purpose of this change. A second, really different provider shows whether the agent depends on the first one.

**Independent Test**: run the agent against a local stand-in that answers in the form of OpenAI's documentation. It needs no key and costs nothing. Real models of other providers are not tried in this change, by the owner's decision of 2026-12-27.

**Acceptance Scenarios**:

1. **Given** the configuration names OpenAI, **When** the stand-in answers with correct causes and quotes, **Then** the agent writes a draft that passes the same checks as one made with Claude.
2. **Given** a model of any provider, **When** it answers with an invented quote, **Then** the code sends the answer back, as today.
3. **Given** a provider that was never used here, **When** the owner adds its package, its entry, a price and a key, **Then** the agent uses it, and no program code was changed.
4. **Given** a chosen provider without a key or sign-in, **When** an agent starts, **Then** it stops before anything is sent and names what is missing, without showing any key.
5. **Given** a provider that is down or refuses the request, **When** an agent runs, **Then** the run ends as "cancelled" with the reason, and no other provider or model is tried.

---

### User Story 3 - Keep the cost limits with every provider (Priority: P1)

Some providers report a price for each answer, others only the number of tokens. The limits must work in both cases, and the owner must see whether a cost was reported or calculated.

**Why this priority**: without it, a change of the provider could switch off the protection against cost.

**Independent Test**: run a stand-in provider that reports only tokens until the limit is reached.

**Acceptance Scenarios**:

1. **Given** a provider that reports only tokens, **When** an agent runs, **Then** the cost is calculated from the prices in the configuration file and counts towards the limits.
2. **Given** such a provider and no price for its model, **When** an agent starts, **Then** it stops before anything is sent.
3. **Given** a finished run, **When** the owner reads its record or `/stats`, **Then** they see provider, model, thinking level, and whether the cost was reported or calculated.

### Edge Cases

- **The file is missing, has an unknown name, a wrong value or a missing value:** the agent stops before anything is sent and names the line or the value. It never falls back to a hidden value.
- **The file is wrong while the watcher runs:** the owner gets one message, and the failed run is not lost. After the file is corrected, the owner can start its analysis.
- **The file changes during an analysis:** the analysis ends with the values it started with.
- **The provider does not know the thinking level:** the run ends with the reason. The level is never changed silently.
- **Another model answers than the one named:** the run ends as "cancelled". A dated version of the named model is accepted, and the record names it.
- **The answer does not have the required form:** it uses up a round, as today.
- **The key appears in evidence or in an answer:** the existing check for known secrets covers the keys of all providers.
- **A limit of zero, a negative limit or a limit without a number:** refused.
- **A price in the file is out of date:** the calculated cost is wrong. The provider's own monthly cap is the last protection.

## Requirements *(mandatory)*

### Functional Requirements

**One file**

- **FR-001**: Provider, model, thinking level and all limits of all agents MUST be read from one configuration file in the main repository. No agent may hold a second value in its code, and no option or setting may override the file silently.
- **FR-002**: Every agent MUST have its own complete entry in the file. Agents share only the file, no values. A missing entry stops the start.
- **FR-003**: The file MUST hold these limits: rounds, time and cost of one analysis, cost of one run, number of new failures that start the agent without a question, and number of new versions of a finding. Its first version MUST hold the values used today: 3 rounds, 15 minutes, 2 US dollars, 6 US dollars, 3 failures and 3 versions.
- **FR-004**: The file MUST NOT hold a key, password or token. It is committed, and its changes are reviewed like code.
- **FR-005**: The complete file MUST be checked before an agent sends anything. A missing, unknown or invalid value MUST stop the start with a message that names it.
- **FR-006**: An agent MUST read the file once at its start and keep these values until it ends. The watcher MUST read it again before each analysis.
- **FR-007**: The watcher and the Slack bot MUST use the same value for the number of new versions of a finding.
- **FR-008**: Texts shown to people MUST name the limits of the file, not fixed numbers.

**Any provider**

- **FR-009**: The root cause agent MUST have two connections: Claude Code, with the present Claude sign-in, and one for all other supported providers, each with its own key. The rest of the agent MUST NOT depend on which provider is used.
- **FR-010**: A further supported provider MUST need only its package, one entry in the file with its site and the name of its key, a price for the model, and the key in `.env`. It MUST NOT need a change of program code. Prompts, checks, limits and records stay the same.
- **FR-011**: For every provider, the model MUST get text only and no tools, its answer MUST be checked against the required form, and the time limit MUST end a request that is still running. FR-018 of [spec 002](../002-root-cause-agent/spec.md) stays in force.
- **FR-012**: The thinking level MUST be passed on as the provider names it, or left to the provider if the file says so. It MUST NOT be replaced by another one. Which words a provider knows is checked before the start only for Claude Code; any other provider refuses a wrong word itself, and the run ends.
- **FR-013**: An agent MUST NOT switch to another provider or model by itself.
- **FR-014**: The model that answered MUST be compared with the one in the file. If they differ, the run ends without a finding.

**Data and keys**

- **FR-015**: Analysis data MUST be sent only to the chosen provider. The agent's container MUST NOT be able to reach the sites of any other provider. An entry can name only one site.
- **FR-016**: The owner enters each key in `.env`. An agent MUST get only the key of its chosen provider, and no other value from there.
- **FR-017**: Keys of all providers MUST be known to the existing check for secrets, and MUST NOT appear in records, messages or errors.
- **FR-018**: Until a provider was tried for real, the documentation MUST say that its connection is tested only against a stand-in. Before its first real use, it MUST also say what it does with the data it gets: how long it keeps it, and whether it trains on it. The owner decides with this information.

**Cost**

- **FR-019**: The cost limits MUST work with every provider. If a provider reports no price, the cost MUST be calculated from its reported tokens and the prices in the file. Without prices, the agent MUST NOT start.
- **FR-020**: An answer without a reported price and without reported tokens MUST end the run, because its cost is not known.
- **FR-021**: A request MUST NOT start if the rest of the limit probably does not cover it. As today, a single answer can go slightly over a limit; the size of an answer MUST be limited where the provider allows it.
- **FR-022**: Every run record and `/stats` MUST name provider, model, thinking level and limits, and whether the cost was reported or calculated. Records from before this change MUST stay readable.
- **FR-023**: Messages MUST NOT name an amount that was neither reported nor calculated. FR-037 of [spec 004](../004-slack-approvals/spec.md) stays in force.

**All agents**

- **FR-024**: The test writing agent MUST take model and thinking level from the same file. A person works with it in Claude Code. If the file names another provider than Claude Code for it, it MUST NOT start, and MUST say why.
- **FR-025**: Every later agent, such as the workflow that writes tests (M4), MUST read this file from its first version on and work with every supported provider.

### Key Entities

- **Configuration file**: one entry for each agent, one for each provider besides Claude Code, and prices for models whose provider reports only tokens. Holds no secret.
- **Connection**: the part that knows how one provider is called. Takes instructions, a request and the required form; returns checked data, the model's name, tokens and, if reported, the cost.
- **Run record**: as in spec 002, now with provider, thinking level, limits and the origin of the cost.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The owner changes the model or a limit of any agent in one file within one minute, without help.
- **SC-002**: Each value of the file is changed once in a test and appears in the next run. A search of the agents' code finds no second value.
- **SC-003**: Ten wrong files, one for each kind of mistake, stop the start before anything is sent, each with a message that names the mistake.
- **SC-004**: With Claude and the first version of the file, one example case of spec 002 gives the same type of leading cause as before. This is the only trial with a real model.
- **SC-005**: With OpenAI in the file, a complete analysis against the stand-in ends with a draft that passes every check. A wrong form, an invented quote, a refused request, a missing price and a time limit each end as this spec says.
- **SC-006**: With a provider that reports only tokens, a run ends as "cancelled" when its limit is reached, and the calculated cost equals a calculation by hand.
- **SC-007**: While one provider is chosen, a request without content from the agent's container to the site of the other one is refused, and the other key is not in the container.
- **SC-008**: Planted keys of two providers appear in no record, message or error.
- **SC-009**: In a test, a provider that the program does not name anywhere is added with entries only, and a complete analysis with it ends with a draft that passes every check.

## Assumptions

- **What changes in earlier specs:** the numbers in FR-024 and FR-026 of [spec 002](../002-root-cause-agent/spec.md) and in FR-041 of [spec 004](../004-slack-approvals/spec.md) become the first values of the file. A changed limit is approved with the pull request that changes the file.
- **Supported is not tried.** A provider works only if its model can answer in a fixed form and reports its tokens; otherwise the run ends. Not supported: providers that need several credentials, such as Amazon Bedrock and Azure, and local models. The owner moved Amazon Bedrock, Azure and all tests with real models of other providers to M7. They need a change of this spec.
- **Claude Code stays a connection of its own.** Anthropic allows the sign-in of a Claude subscription only for Claude Code and its own applications. Any other program needs a key, which is billed separately.
- **OpenAI** is the example of a second provider. How it is called, its thinking levels and its prices are looked up in its documentation during planning, not assumed here. A key is needed only for its first real use, together with a monthly cap set by the owner there.
- A stand-in shows that our side follows the documentation. It does not show that the real service behaves like that, or how good another model is.
- The one trial with Claude draws additional cost and is agreed with the owner before it starts.
- Prices are in US dollars and are entered by hand. Reading them from a provider is not part of this change.
- Prompts stay the same for all models. Whether another model needs other prompts is not known before it is tried.
- **Not part of this change:** trials and comparisons with real models of other providers, different models for the steps of one analysis, automatic choice of the cheapest model, local models, and writing tests with another provider. The last one comes with M4.
- One owner runs the agents on their computer, as today.
