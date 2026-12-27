# Tasks: One model configuration for all agents

**Input**: Design documents from `docs/features/005-model-configuration/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/connection.md

**Tests**: the constitution asks for a failing test before new logic. "Test, then" means: see it fail first.

`[P]`: can be done in parallel. PR 1 is phases 1 to 3, PR 2 is phases 4 to 6.

## Phase 1: Setup

- [x] T001 Add agents/config.toml with today's values, as in data-model.md

## Phase 2: Foundation

- [x] T002 Test, then write agents/settings.py: read and check the whole file, and give an agent its values. One test in agents/tests/test_settings.py for each of the ten mistakes of quickstart.md row 2, and one for a key in an unknown field that the message must not show. Rules: data-model.md `Config.provider`, `Config.model`, `Config.thinking`, `Config.rounds`, `Config.minutes`, `Config.usd_per_analysis`, `Config.usd_per_run`, `Config.failures_without_question`, `Config.new_versions`, `Price.input`, `Price.output`, `Price.most_input`, `Price.most_output` (FR-001, FR-002, FR-004, FR-005, SC-003)

**Checkpoint**: the file is read and checked, and nothing uses it yet.

## Phase 3: User Story 1 - Change model and limits in one place (P1)

**Goal**: every agent uses the values of the file, and behaves as before with the first version.

**Independent test**: quickstart.md rows 1 and 2.

- [x] T003 [US1] Test, then move the call of Claude Code from agents/root_cause/model.py to agents/root_cause/connections.py with model and `--effort` from the settings. The limits and the check of the answer stay in model.py. A dated version of the model is accepted, an answer without a cost ends the run (FR-011 to FR-014, FR-020)
- [x] T004 [US1] Test, then let agents/root_cause/graph.py, group.py and rewrite.py take rounds, minutes and costs from the copy of the file next to the evidence, also in their texts (FR-003, FR-006, FR-008)
- [x] T005 [US1] Test, then let agents/root_cause/start.py check the file, put the copy next to the evidence before the check for secrets, and take the container's time from it. Add agents/settings.py to agents/Dockerfile and agents/.dockerignore (FR-005, FR-006)
- [x] T006 [US1] Test, then let agents/root_cause/watch.py read the file at its start and before each analysis: number of failures without a question, new versions, and a wrong file, which ends in a question with the reason and uses up no new version (FR-006, FR-007)
- [x] T007 [P] [US1] Test, then let approvals/bot.py, inbox.py and texts.py take the number of new versions from the file, mounted read-only in approvals/compose.yaml. Without a valid number, the bot does not start (FR-007, FR-008)
- [x] T008 [US1] Test, then add provider, thinking and costFrom to agents/root_cause/draft.py, readable.py and stats.py. A record from before this change stays readable (FR-022)
- [x] T009 [P] [US1] Test, then write agents/write_tests.py: starts Claude Code in the container of agent/ with model and thinking level, and refuses another provider. Name it in agent/README.md (FR-024)
- [x] T010 [US1] Search agents/, agent/ and approvals/ for values that the file holds, and remove what is left (SC-002). Update agents/README.md and approvals/README.md
- [x] T011 [US1] Real trial, after the owner agreed: example case B of spec 002 with the first version of the file (SC-004), and a look at the start of the test writing agent. Done on 2026-12-27: again environment, probable, with 2 calls, 16.1 s and $0.26 (before: 18.3 s, $0.27). The test writing agent opened with Opus 5.6

**Checkpoint**: PR 1. After the merge, the owner rebuilds the bot, or asks for it.

## Phase 4: User Story 2 - Run an agent with another provider (P1)

**Goal**: the root cause agent works with OpenAI, as far as a stand-in can show it.

**Independent test**: quickstart.md rows 3, 4, 6 and 7.

- [x] T012 [US2] Write a local stand-in for OpenAI in agents/root_cause/tests/openai_server.py, in the form of contracts/connection.md. It also refuses a request that breaks the documented rules
- [x] T013 [US2] Test, then add the connection to OpenAI in agents/root_cause/connections.py: every row of "How a request ends" in data-model.md, no tools, no second attempt, no redirect, time limit, and no key in any reason (FR-009 to FR-014, FR-017)
- [x] T014 [P] [US2] Test that the form of every answer in agents/root_cause/rules.py and rewrite.py keeps OpenAI's rules for strict answers
- [x] T015 [US2] Split agents/compose.yaml and agents/squid.conf by provider. Test, then let agents/root_cause/start.py choose the files and hand over only the key of the chosen provider from .env. Without a key, it stops before the container starts. Add an empty `OPENAI_API_KEY` to .env.example (FR-015, FR-016)
- [x] T016 [US2] Show both directions with the real container and a made-up key, without sending a request to a provider (SC-007). Done on 2026-12-27: each container reached only the sites of its own provider, and held only its own key or sign-in
- [x] T017 [US2] Run a complete analysis against the stand-in, with a draft that passes scripts/check-finding.ts (SC-005)

## Phase 5: User Story 3 - Keep the cost limits with every provider (P1)

**Goal**: the limits work without a reported price.

**Independent test**: quickstart.md row 5, and a run that ends at its limit.

- [x] T018 [US3] Test, then calculate the cost in agents/root_cause/connections.py, limit the size of the answer to the rest of the limit, and end the run if the cost is not known (FR-019 to FR-021, SC-006)
- [x] T019 [US3] Test that a run and a run with several failures end as "cancelled" at their limits with calculated costs, and that `/stats` says "calculated" (FR-022, FR-023)

## Phase 6: Finish

- [x] T020 Plant keys of both providers in evidence, answers and errors, and show that they reach no record, message or draft (SC-008)
- [x] T021 [P] Update README.md, agents/README.md, docs/technical-debt.md and the contract model-call.md of spec 002: how to change a value, how to add a provider, what OpenAI does with the data, and that its connection is tested only against a stand-in (FR-010, FR-018)
- [x] T022 The owner changes one limit without help and measures the time (SC-001). Done on 2026-12-28: less than a minute
- [x] T023 Run `/speckit-converge` and mark this list

**Checkpoint**: PR 2, with the results of T011.

## Dependencies

- T001, T002 before everything else. T003 before T004 and T008; T004 and T005 before T006
- T007 and T009 need only T002 and can be done at any time after it
- Story 2 needs story 1. T012 before T013. T018 belongs to the same file as T013 and follows it
- Stories 2 and 3 go into the same pull request: without T018, a run with OpenAI would have no cost limit
- FR-025 has no task here. It is a rule for the agents of M4

## Order of work

Story 1 is useful alone and is the first pull request. Stories 2 and 3 follow together.

In parallel after T002: T003, T007 and T009.

## Phase 7: Convergence

- [x] T024 Test, then name the limits in `/stats`, not only what is left of them, in agents/root_cause/stats.py per FR-022 (partial)

## Phase 8: LangChain for every provider besides Claude Code (change of 2026-12-27)

Replaces the hand-written connection of T013 and the files per provider of T015, which were never merged. The stand-in, the tests of behaviour, the cost and the limits stay.

- [x] T025 The owner approves the change of spec and plan
- [x] T026 Test, then change agents/settings.py and agents/config.toml: `claude-code` instead of `anthropic`, entries for providers, and the check of data-model.md `Config.provider`, `Config.thinking`, `Provider.site`, `Provider.env`, `Provider.options` (FR-005, FR-010, FR-012). agents/write_tests.py accepts only `claude-code` (FR-024)
- [x] T027 Add `langchain` and `langchain-openai` with pinned versions to agents/pyproject.toml and agents/uv.lock
- [x] T028 Test, then replace the connection to OpenAI in agents/root_cause/connections.py by one through LangChain, as in contracts/connection.md. The tests of T013 and T018 stay, except where they name the old form of a request (FR-009 to FR-014, FR-019 to FR-021)
- [x] T029 Test, then let agents/root_cause/start.py take site and key name from the entry, with compose.claude-code.yaml and compose.key.yaml instead of files per provider. agent/as-bot.ts keeps back every value whose name ends in `_API_KEY` (FR-015 to FR-017)
- [x] T030 Test that a provider which the program names nowhere works with entries only (SC-009), and search for names of providers that are left in the code
- [x] T031 Repeat the network check of T016 with the new files (SC-007). Done on 2026-12-27: each container reached only its own sites, and LangChain was refused at another site
- [x] T032 Update agents/README.md, docs/technical-debt.md and .env.example: how to add a provider, which ones are not supported, and that none besides Claude Code was tried
- [x] T033 Real trial, after the owner agreed: example case B with `claude-code`, because the files of the container changed. Done on 2026-12-27: environment, probable, as before; 2 calls, 12.4 s, $0.26 (SC-004)
- [x] T034 Run `/speckit-converge` again. Done on 2026-12-27: no gap found
