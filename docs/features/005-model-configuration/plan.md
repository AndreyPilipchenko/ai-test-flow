# Implementation Plan: One model configuration for all agents

**Changed**: 2026-12-27, after PR 1: LangChain calls all providers besides Claude Code

**Branch**: `feature/005-model-configuration-plan` | **Date**: 2026-12-27 | **Spec**: [spec.md](./spec.md)

## Summary

One file, `agents/config.toml`, holds provider, model, thinking level, limits and prices. One small module reads and checks it. The root cause agent gets a checked copy with each analysis. `model.py` keeps the limits that count for every provider, and hands each request to one of two connections: Claude Code as today, or LangChain for every other provider. The container gets only the key and the network access of the chosen provider.

## Technical Context

- **Language**: Python 3.12. New dependencies: `langchain` and `langchain-openai`, pinned. The lock file grows from 40 to 46 packages. `langgraph` stays as it is
- **Storage**: the committed file, and its copy in the evidence folder of each analysis
- **Testing**: `unittest`, with the fake `claude` command and a local stand-in for OpenAI. No key, no cost
- **Runs on**: the owner's computer and the agent's container, as today
- **Limits today**: 3 rounds, 15 minutes, 2 and 6 US dollars, 3 failures, 3 new versions. They become the first values
- **Not tried**: any real service besides Claude. What we know about LangChain comes from a trial against our stand-in, and about OpenAI from its documentation, both on 2026-12-27, see [research.md](./research.md)

## Constitution Check

| Principle | How the design meets it | Result |
|---|---|---|
| **I. A person decides** | A changed limit needs a merged pull request; the file has the highest risk tier. The owner enters the keys | Pass |
| **II. Evidence before claims** | The documentation says that all providers besides Claude Code are tested only against a stand-in | Pass |
| **III. Spec first** | Approved in #67. The change for LangChain is approved before its code is written | Pass |
| **IV. Test first** | Each rule of [data-model.md](./data-model.md) gets a failing test first | Pass |
| **V. Smallest change** | One existing library instead of one connection of ours for each provider. No plug-in system of our own, no second folder | Pass |
| **Limits: no tools for the model** | LangChain gets no tools, and an answer with a tool call is refused | Pass |

Checked again after the design: no exception.

## Design

**Where a value comes from.** Every agent has its own complete section, and only the prices are used by all. A value that several agents need is written once for each of them, so that a change for one agent never changes another. Nothing else is read: no option, no environment variable, no default in the code.

**One copy for each analysis.** `start.py` and the watcher check the file, then put a copy next to the evidence. The container reads only this copy, so a later change cannot reach a running analysis, and the copy shows afterwards what was used. The existing check for secrets covers it too.

**A wrong file while the watcher runs.** For new failures, the watcher sends its question with **Investigate** and the mistake as the reason. After the correction, the owner presses it. Alerts and known failures need no model, so they work as before. Request changes is refused with the reason and does not count as one of the three. The watcher writes `"counts": false` into the stored answer, so that the bot, which counts the answers, agrees.

**Limits for every provider.** `Model.ask` keeps the time limit, the cost limit and the check of the answer. A connection only sends one request and returns data, model, tokens and cost.

**LangGraph and LangChain.** LangGraph stays and runs the steps of the agent: propose, check, disprove, repeat. LangChain is used only inside one step, for the request to the model. Its agents, tools, memory and tracing are not used.

**One connection for all other providers.** `init_chat_model` gets provider, model, key, size of the answer and thinking level under the same names for every provider. The answer comes back in the required form, with its tokens and the reason why it ended. What LangChain does not do stays ours: the hard time limit, the cost, only one attempt, the comparison of the model's name, and errors of which only the type is kept, because their text can hold the key. An answer that ended for any reason besides a normal end is refused.

**Claude Code stays.** It is called `claude-code` in the file, so that `anthropic` can mean Claude with a key, as in LangChain. Anthropic allows the sign-in of a subscription only for its own applications.

**Adding a provider.** `uv add` with its package and a pinned version, an entry `[providers.<name>]`, a price, and the key in `.env`. The name is the one that LangChain uses.

**Cost with these providers.** Their answers name tokens, not a price. The cost is calculated from the prices in the file. The size of an answer is limited to what the rest of the limit can pay. For this, each byte of the request counts as a full token, which is more than it can be. Tokens that were written to a cache can have another price, so the cost is then not known and the run ends. The entry of OpenAI switches caching off.

**Isolation.** `compose.yaml` keeps what all runs share. `compose.claude-code.yaml` adds the Claude sign-in, `compose.key.yaml` adds one key. `start.py` writes the one site of the chosen provider into the folder of the run, and the proxy reads it from there. A run with a key cannot see the Claude sign-in, and the other way round.

**Test writing agent.** `agents/write_tests.py` starts Claude Code in the existing container with model and thinking level from the file, and refuses another provider. Rounds, time and cost limits do not apply: a person works with it and can stop it at any time.

**Slack bot.** It reads the number of new versions at its start from the same file, mounted read-only. After a change of this value, the bot is restarted. The watcher checks the number again, so an old bot cannot allow more.

## Project Structure

### Documentation

```text
docs/features/005-model-configuration/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md
└── contracts/connection.md
```

### Source Code

```text
agents/
├── config.toml                   new: the one file
├── settings.py                   new: reads and checks it, standard library only
├── write_tests.py                new: starts the test writing agent
├── compose.yaml                  shared part
├── compose.claude-code.yaml      new: Claude sign-in
├── compose.key.yaml              new: the key of any other provider
├── pyproject.toml, uv.lock       LangChain
├── tests/                        new: tests of settings.py and write_tests.py
└── root_cause/
    ├── model.py                  limits for every provider
    ├── connections.py            new: Claude Code, and LangChain for all others
    └── graph, group, rewrite, start, watch, draft, stats   no fixed numbers any more
approvals/
├── inbox.py, bot.py, texts.py    number of new versions from the file
└── compose.yaml                  mounts the file read-only
```

**Structure Decision**: `settings.py` stands beside the agents, because all of them use it. `connections.py` stays inside the root cause agent until a second agent of ours needs it (M4).

## Order of pull requests

| PR | Content | Proof |
|---|---|---|
| **1** | This plan, the file, all agents and the bot read it, provider and thinking level in the records | All tests with the stand-in; then one example case with the real Claude, after the owner agreed |
| **2** | This change, LangChain, calculated cost, isolation per provider, documentation, results of the trial | Stand-in and network check, without a key; then one example case with the real Claude, after the owner agreed |

## Risks

| Risk | Answer |
|---|---|
| LangChain or a provider's package changes how it behaves | Versions are pinned, and the tests against the stand-in run before every update |
| More packages see the evidence and the key | Only the packages of providers that are used are installed. The proxy lets a run reach only one site |
| A real service behaves differently from the stand-in | Said in the README. The first real use starts with one case and a monthly cap |
| A price in the file is out of date | The date stands next to it. The cap at the provider is the last protection |
| Claude Code replaces an unknown thinking level silently | The check knows which Claude models have levels and refuses the rest. An organization can still cap a level; Claude Code reports this only in its debug log |
| The change touches every limit | The first values equal today's, and the existing tests stay as they are, except where they set a limit |

**Way back:** revert the pull request. Stored records stay readable in both directions.
