# Agents

One folder per agent, in Python with LangGraph. The AI model gets text and returns data. It has no tools: code reads, searches, checks and writes.

## Root cause agent

Explains why one test did not pass, and writes a draft finding for review. Playwright decides pass or fail, never this agent. [Spec and plan](../docs/features/002-root-cause-agent/spec.md)

**Needs:** Docker, Node 24, Python 3.12 or newer, `.env`, an up-to-date clone of `ai-test-flow-tests` in this folder, and the Claude sign-in of the [test writing agent](../agent/README.md).

```text
gh run download <run> -R <owner>/ai-test-flow-tests -n evidence -D test-results/failed
python agents/root_cause/start.py --case TC-001 --finding F-001 --run test-results/failed
```

Add `--second <folder>` with a run that separates the possible causes, for example the same test on the fixed version. Only then can a cause be "confirmed".

| Where | What |
|---|---|
| `findings/F-001/` | The draft. Read `finding.md` first. Nothing is committed |
| `agent-runs/<time>/` | Record, requests, answers and a copy of the evidence. Ignored by Git; delete it when you like |

### Start by itself after a failed run

```text
uv run --locked --project approvals python agents/root_cause/watch.py
```

It checks once a minute for finished runs of **Checks** that were started by hand on `main`, and writes a message to `agent-runs/inbox/` for each failed one: an alert, the known findings, a finished analysis or a question. Up to three new failures start the agent at once, more only after an answer. It needs the agent bot's app with the rights **Actions: Read-only** and **Contents: Read and write**. One token only reads test runs, one only reads the requests of this repository, and one only writes its content.

- Runs that ended before the first start are left alone. `--run <number>` handles one of them.
- `agent-runs/watch.json` holds what was handled. After a stop during an analysis, the watcher asks before it spends money again.
- **Investigate** in a request to close a bug works only while the watcher runs. It analyses only the tests that the request names, or names the finding that explains them already.
- Drafts stay in `agent-runs/<time>/output/F-xxx/draft/`. **Continue** in Slack pushes exactly the shown draft to the public branch `bot/finding-f-xxx` and requests its bug or task, which still needs Approve. **Cancel** publishes nothing and deletes nothing.
- **Request changes** in Slack makes a new version in a new folder, at most three times for a finding. **Change the text** rewrites only the title and text; **Analyse again** repeats the whole analysis with your note as a hint. Both use AI and draw additional cost. The earlier version stays, and your note is never published.

### See how it worked

```text
python agents/root_cause/stats.py
python agents/root_cause/stats.py F-003
```

Shows the last analysis, or the newest one of a finding: result, rounds, why answers were sent back, time, cost, tokens, what is left of the limits, and your answers in Slack. It uses no AI and sends nothing. While the watcher runs, `/stats` in Slack shows the same. Approve and Reject are not part of it, because GitHub keeps them.

**Limits:** 3 rounds, 15 minutes and 2 US dollars per run. Claude Code checks its spending limit only after an answer, so an unusually expensive answer can go slightly over. A normal run cost about $0.54. Several failures of one run together get at most 6 US dollars; five failures with two causes cost $1.33.

**Please check in each draft:** do the quotes really show the cause? "Confirmed" means that the second run fits, not that the explanation is complete. A possible new vulnerability is reported privately and never committed.

## Tests

Free, without a sign-in:

```text
uv run --locked --project agents python -m unittest discover -s agents
```
