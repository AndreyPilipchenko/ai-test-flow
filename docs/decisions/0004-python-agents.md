# 0004: Agents in Python with LangGraph

- **Date:** 2026-12-25
- **Status:** accepted when this pull request is merged

## Decision

New AI agents are written in Python with [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) 1.3.6, in `agents/`. The first one is the [root cause agent](../features/002-root-cause-agent/spec.md).

| Language | Used for |
|---|---|
| **Python 3.12** | Agents and new checks |
| **TypeScript** | Playwright tests, and what Playwright loads, such as the outcome reporter |

Existing TypeScript checks keep working. They move to Python when they need a change anyway, and only after both versions give the same result on the same inputs.

**Changed 2026-12-28:** the owner moved the checks to Python without waiting for another change: local files, work item links, risk tier, findings and traceability. So did the scripts that collect the evidence, build the report and publish a bug. The masking of secrets stays TypeScript, because Playwright's reporter loads it. Python scripts ask it through `scripts/masking.py`, so that its rules exist only once.

## Why

- **Control:** steps, limits and checks are code that can be tested, instead of a long instruction that a model may not follow.
- **Several agents are planned.** They share the same loop: propose, check, challenge, retry or stop.
- **Portfolio:** the owner wants to show Python and LangGraph.

For the root cause agent alone, LangGraph would be more than needed. Whether it helps is measured: the same example cases are also given to one plain model request, and both results are published.

## Rules for agents

1. **The model gets no tools.** Code reads, searches and writes. The model receives text and returns data in a fixed format.
   **Changed 2026-12-29:** the [test case agent](../features/008-test-cases/spec.md) may read its own checkout of the test repository, and nothing else. It cannot write files or run commands. In trials, this used our harness and existing cases as well as an AI with all tools, for less money and with every step still in code.
2. **Approval stays in GitHub.** LangGraph can pause for a person, but it does not prove who answered.
3. **Agents hand over through files** that a person approves in a pull request.
4. **No tracing service.** LangSmith is switched off explicitly.
5. **One file knows how the model is called.** For now it uses the `claude` command that is signed in inside the agent container, so no API key is needed.

The test harness is not affected. It works on files and runs tests, so it keeps its own tools inside the container.

## Alternatives

| Option | Why not |
|---|---|
| Claude Code skills | Quicker to write, but the steps are instructions, not enforced code |
| LangGraph for TypeScript | One language fewer, but the owner chose Python |
| Plain Python without a framework | Enough for one agent. It is the comparison in the example cases |

## Known limits

- Two languages to maintain until the move is finished.
- The sign-in belongs to one person, so agents run on their computer only. Running them in GitHub Actions needs an API key.
- Each model call starts a new process, which is slower than a direct API call.
