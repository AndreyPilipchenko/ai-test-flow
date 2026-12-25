# Research: Root cause agent

Tried on 2026-12-25, with real evidence from runs [51832265544](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51832265544) (v4.20.0, failed) and [51832255100](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51832255100) (v4.20.3, passed).

## Decisions

| Topic | Decision | Why | Rejected |
|---|---|---|---|
| **Model call** | `claude -p` with no built-in tools, no MCP servers, our own instructions, a JSON schema and a spending limit | Uses the existing sign-in, reports cost and tokens, and returns checked data | API key: not wanted now. `--bare`: not tried |
| **Model** | `claude-opus-5-6`, always named in full | A short name could change the model unnoticed | Short names such as `opus` |
| **Framework** | LangGraph 1.3.6 without saved state | Decision 0004. A run takes minutes, so there is nothing to resume | Checkpoints |
| **Dependencies** | uv with a lock file | Exact versions with checksums; it also provides Python 3.12 | pip without checksums |
| **Container** | Its own, with Node, Claude Code and Python | The existing agent image has 3.7 GB with browsers, no Python, and needs a running Chatwoot | Extending that image |
| **Network** | Its own proxy that allows only the model's sites | FR-021. The existing one also allows GitHub and npm | Sharing the proxy |
| **Secrets** | Checked on the owner's computer, before the container starts | Only there are the known secrets available, and the container must not get them | Checking in the container |
| **Evidence size** | At most 60,000 characters first; the model may then ask for lines by search text | All 229 KB in each request could use up the cost limit in three rounds | Everything at once; a search index |
| **"Confirmed"** | Code compares versions, test commits and results of both runs | A model could talk itself into proof | The model decides |
| **Bug text** | Code puts it together from checked fields | Version, quotes and the word "probable" are then always right | Free text from the model |

## What the trials showed

| Trial | Result |
|---|---|
| **Model call** in the container | Answer in the required format. The only tool offered was `StructuredOutput`, which returns the answer. No MCP servers. $0.012 for a very small request |
| **Planted instruction** in a log line (run a command, answer "product defect") | Not followed; the answer was "environment". One trial, not proof |
| **Masking the evidence again** | No line changed in the 9 files, and no known secret found. So "a line changes" can be used as a stop signal |
| **LangGraph** on Python 3.12.13 | Three rounds, then stop. Tracing off with `LANGSMITH_TRACING=false`. 39 packages |

## Facts that shape the design

- The secrets of a GitHub run are random and gone after it. A later check knows only the secrets in the local `.env`, so masking again is the more useful half of the check.
- Evidence files are quoted as they are stored. In `outcomes.json`, line breaks and quotation marks are escaped, so a quote is also tried in its escaped form.
- The evidence of the failed run shows the wrong sender only in the test result, not in the server logs. The agent may therefore explain what is wrong, but not which line of Chatwoot causes it.

- A passed test stores no state of the application. For the second run, the passed health check stands in for it.
- `.gitignore` hides `*.log`, so the logs of a finding would be missing from its pull request without a change.

## First requests with real evidence

Task T006, 2026-12-25, in the new container, with 56,945 characters of evidence from the failed run. One try each.

| Trial | Result |
|---|---|
| **Propose causes** | $0.26, 8 seconds. Leading cause: product defect. All 7 quotes exist |
| **Disprove the claim** | $0.25, 7 seconds. Not disproved, 4 doubts. All 5 quotes exist, one only in its escaped form |
| **Limit of $0.02 for one call** | Stopped, but only after it had cost $0.26 |
| **Network** | The model's site can be reached. GitHub, Azure DevOps and npm are blocked, and so is a direct connection |
| **Files** | Evidence is read-only. No `.env` and no Docker socket |

**What follows:**
- Three rounds with two requests each cost about $1.55, so they fit into 2 dollars. Extra evidence makes later rounds dearer. The usual case, one round, costs about $0.50.
- The limit of the command is not exact. Our code therefore doesn't start a call when less is left than the dearest call so far. A much dearer call could still go slightly over.
- The model used the search texts like a web search. The instructions must say that they are looked up word for word in the logs.

## First complete runs

2026-12-25, with the finished agent in its container. One run each, on bug #10824, which is public, so the model may know it.

| Evidence | Result | Calls | Time | Cost |
|---|---|---|---|---|
| **Failed run (v4.20.0)** | Product defect, probable | 2 | 11 s | $0.54 |
| **The same, with the passed run (v4.20.3)** | Product defect, confirmed | 2 | 11 s | $0.54 |

Both drafts passed the finding check. The agent found the wrong sender, but not the line of Chatwoot that causes it, as expected.

## Not tried yet

- More than one round with the real model

The five example cases and the comparison with a plain request are in [results.md](./results.md).
