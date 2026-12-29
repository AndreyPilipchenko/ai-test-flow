# Agents

One folder per agent, in Python with LangGraph. The AI model gets text and returns data. It has no tools: code reads, searches, checks and writes. One exception: the [test case agent](#test-cases) may read its own checkout of the test repository.

## Configuration

[config.toml](config.toml) holds provider, model, thinking level and limits of all agents. Each agent has its own complete section, `[root-cause]`, `[test-writing]`, `[knowledge]`, `[requirement-review]` and `[test-cases]`, and a change in one changes no other. [Spec and plan](../docs/features/005-model-configuration/spec.md)

- Every start checks the whole file. A mistake stops the start before any cost, and the message names the field.
- The watcher reads the file again before each analysis. If it is wrong then, the watcher asks in Slack, and you press **Investigate** after the correction.
- The Slack bot reads `new_versions` only when it starts, so restart it after a change of this value.
- `thinking = "default"` leaves the level to the model.
- The test writing agent has no limits, because a person works with it. It runs only with `claude-code`.
- The test case agent also runs only with `claude-code`, because it reads files.

### Providers

| `provider` | Called through | Signs in with | Cost | Tried for real |
|---|---|---|---|---|
| `claude-code` | Claude Code | The Claude sign-in of the [test writing agent](../agent/README.md), also a subscription | Reported with each answer | Yes |
| Any entry `[providers.<name>]` | [LangChain](https://docs.langchain.com/oss/python/integrations/chat) | An API key in `.env` | Calculated from the tokens and the price in `config.toml` | **No.** Tested only against a stand-in for OpenAI |

LangGraph runs the steps of the agent, whichever provider is used. The container of a run gets only one key or sign-in, and reaches only the site of this provider.

**To add a provider**, for example Google. No program code changes:

1. Add its LangChain package with a pinned version: `uv add --project agents langchain-google-genai==<version>`.
2. Add its entry and a price to `config.toml`. The name of the entry is the one that LangChain uses:

   ```toml
   [providers.google_genai]
   site = "generativelanguage.googleapis.com"
   env = "GOOGLE_API_KEY"

   [prices."<model>"]
   ```

3. Read what the provider does with the data it gets: the evidence of the failed test is sent there. OpenAI says that it does not train on it unless you agree, and keeps logs against abuse for up to 30 days ([Your data](https://developers.openai.com/api/docs/guides/your-data), read on 2026-12-27).
4. Create a key with a monthly cap and enter it in `.env`.
5. Set `provider`, `model` and `thinking` of the agent, and start with one example case.

The model must be able to answer in a fixed form and report its tokens. Otherwise the run ends.

**Not supported yet:** Amazon Bedrock and Azure, because they need more than one key and site, and local models. They are planned for M7, like the first real tests with other models.

## Root cause agent

Explains why one test did not pass, and writes a draft finding for review. Playwright decides pass or fail, never this agent. [Spec and plan](../docs/features/002-root-cause-agent/spec.md)

**Needs:** Docker, Node 24, Python 3.12 or newer, `.env`, an up-to-date clone of `ai-test-flow-tests` in this folder, and the sign-in or key of the chosen [provider](#providers).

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

It checks once a minute for finished runs of **Checks** that were started by hand on `main`, and writes a message to `agent-runs/inbox/` for each failed one: an alert, the known findings, a finished analysis or a question. Up to `failures_without_question` new failures start the agent at once, more only after an answer. It needs the agent bot's app with the rights **Actions: Read-only** and **Contents: Read and write**. One token only reads test runs, one only reads the requests of this repository, and one only writes its content.

- Runs that ended before the first start are left alone. `--run <number>` handles one of them.
- `agent-runs/watch.json` holds what was handled. After a stop during an analysis, the watcher asks before it spends money again.
- **Investigate** in a request to close a bug works only while the watcher runs. It analyses only the tests that the request names, or names the finding that explains them already.
- Drafts stay in `agent-runs/<time>/output/F-xxx/draft/`. **Continue** in Slack pushes exactly the shown draft to the public branch `bot/finding-f-xxx` and requests its bug or task, which still needs Approve. **Cancel** publishes nothing and deletes nothing.
- **Request changes** in Slack makes a new version in a new folder, at most `new_versions` times for a finding. **Change the text** rewrites only the title and text; **Analyse again** repeats the whole analysis with your note as a hint. Both use AI and draw additional cost. The earlier version stays, and your note is never published.

### See how it worked

```text
python agents/root_cause/stats.py
python agents/root_cause/stats.py F-003
```

Shows the last analysis, or the newest one of a finding: result, rounds, why answers were sent back, time, cost, tokens, what is left of the limits, and your answers in Slack. It uses no AI and sends nothing. While the watcher runs, `/stats` in Slack shows the same. Approve and Reject are not part of it, because GitHub keeps them.

**Limits:** see [Configuration](#configuration). `usd_per_run` is for several failures of one test run together. Claude Code checks its spending limit only after an answer, so an unusually expensive answer can go slightly over. A normal run cost about $0.54; five failures with two causes cost $1.33.

**Please check in each draft:** do the quotes really show the cause? "Confirmed" means that the second run fits, not that the explanation is complete. A possible new vulnerability is reported privately and never committed.

## Tests

Free, without a sign-in:

```text
uv run --locked --project agents python -m unittest discover -s agents
```

## Knowledge base

Finds the right place in the documentation, findings, specs and tests of both repositories and in the Chatwoot help center, or answers a question from them with sources. [Spec and plan](../docs/features/006-knowledge-base/spec.md)

**Needs:** Git, Node 24, `.env`, and the clone of `ai-test-flow-tests` in this folder. `ask` also needs Docker and the sign-in or key of the [provider](#providers).

```text
uv run --locked --project approvals python agents/knowledge/ask.py update
uv run --locked --project approvals python agents/knowledge/ask.py sync
uv run --locked --project approvals python agents/knowledge/ask.py search how many logins are allowed
uv run --locked --project approvals python agents/knowledge/ask.py ask "May a transcript show the agent's email address?"
uv run --locked --project approvals python agents/knowledge/ask.py metrics
uv run --locked --project agents python agents/knowledge/validate.py
```

| Command | What it does |
|---|---|
| `update` | Reads the merged files of both repositories and the newest test results again. Run it after a merge. Drafts and local files never get in |
| `sync` | Reads new and changed English articles of the Chatwoot help center, one at a time with a pause, then updates. The first time takes some minutes. The text stays on your computer. If the site does not answer or looks different, the old copy stays |
| `search` | Shows the five best places with kind, date and link. Word search only: free, without AI |
| `ask` | **Draws additional cost.** Answers with a quote and a link for every statement, or says "No information about this in the knowledge base" and names the closest places |
| `metrics` | Shows how the knowledge base was used in the last 7 days, or in `--days 30`: questions, "Not found", statements that the check sent back, Helpful and Wrong, time and cost. Free |
| `validate.py` | Measures how often the right place is among the first five, with the questions of [questions.json](knowledge/questions.json). Also runs in each pull request, without the questions about the help center |
| `validate.py --answers` | **Draws additional cost.** Asks all questions. At the limit of a day it stops; start it again the next day. Needs `--project approvals`, like the next two |
| `validate.py --judge` | Shows 20 answers, and those to questions without an answer. You type `y` or `n`: does the source support the statement, is the answer right? Ctrl+C stops, and nothing is lost |
| `validate.py --report` | All numbers of the validation as Markdown |

- **`search` finds words, not meaning.** "Security hole" does not find "vulnerability". It had a right place among its first five for only 20 of 40 questions, so try other words. `ask` lets the AI guess fitting words first, and got a right place for 39 of 40. [All results](../docs/features/006-knowledge-base/results.md)
- **Code checks that every quote exists.** It cannot check that the quote proves the statement, so open the link before you rely on an answer. Statements without a real quote are left out, and the answer says how many.
- **In Slack:** `/ask` and the question, while the watcher runs. Questions are answered one after the other, also during an analysis. A question that was interrupted is not repeated, because it may have cost money already.
- The limits are in the section `[knowledge]` of [config.toml](config.toml): for one question, for one day, and how many passages the AI gets. A question whose cost is not known counts with its whole limit.
- Each question leaves a folder in `agent-runs/knowledge/questions/`, with question, places, answer, time and cost. It stays on your computer.
- `update` masks real secrets and names their places: secret values from `.env`, and texts in the fixed format of a key, such as a Slack token. Words like "password" and made-up examples stay. [Exact definition](../docs/features/006-knowledge-base/spec.md) (FR-024)
- A pull request that removes the right place of a question fails its check. Correct the question in the same pull request.
- The search file is `agent-runs/knowledge/search.db`. You can delete it; `update` builds it again.

## Requirement review

Reads the draft of a Chatwoot spec before you approve it, and lists what is unclear, contradicts another source or cannot be tested. You answer, and it suggests new wording from your answers. It changes the draft only after your yes, and never commits anything. [Spec and plan](../docs/features/007-requirement-review/spec.md)

**Needs:** Git, Docker, the sign-in or key of the [provider](#providers), `.env`, and the [knowledge base](#knowledge-base) after `update`, better also after `sync`.

```text
uv run --locked --project approvals python agents/requirement_review/review.py ai-test-flow-tests/specs/SPEC-003-name/spec.md
uv run --locked --project approvals python agents/requirement_review/review.py ai-test-flow-tests/specs/SPEC-003-name/spec.md --new
```

| Start | What it does |
|---|---|
| The first one | **Draws additional cost**, at most `usd_per_step` in the section `[requirement-review]` of [config.toml](config.toml). Shows up to 10 points, each with its quote and a question |
| Again | Free. Shows the same points with your answers, and asks for those that are open |
| When no point is open | Offers new wording. **Draws additional cost**, at most `usd_per_step`, and asks you first. It is free if you left all points open |
| With `--new` | **Draws additional cost.** Reviews the present text. What you called "not a problem" stays away |

- **For each point** type an answer in any language, `/open` to leave it open, `/fine` if it is not a problem, or Enter to decide later. Each answer is saved at once, so you can stop with Ctrl+C.
- **New wording** shows each changed line next to the answer it comes from. `y` writes it to the draft, `n` keeps the draft. Your decisions go into "Sources" with their date, and points you left open into "Open questions".
- If two answers, or an answer and an approved requirement, contradict each other, you get a new point first. If you leave it open, these answers are not used.
- **Code drops every line without an answer.** It cannot see whether a line says more than your answer, so read each one. On five examples every changed line came from an answer, but one new criterion could not be tested. [Results](../docs/features/007-requirement-review/results.md#new-wording)
- **Code checks that every quote exists.** It cannot check that the point is right. No points does not mean that the draft is complete.
- A draft that is not in the format of the test repository, or holds a real secret, is refused before any cost.
- Each review leaves a folder in `agent-runs/requirements/`, with draft, points, answers, wording, time and cost. It stays on your computer.
- The drafts in [examples](requirement_review/examples/) have planted problems, to measure the agent: it found 8 of 10. The owner called its 7 other points useful. [Results](../docs/features/007-requirement-review/results.md)

## Test cases

Writes the test cases of a Chatwoot spec as a draft, and shows for each criterion which step proves it. You ask for changes in your own words, and after your yes it writes `test-cases.md`. The approval stays your merge or the message in Slack, as before. [Spec and plan](../docs/features/008-test-cases/spec.md)

**Needs:** Git, Docker, the Claude sign-in, `.env`, a clone in `ai-test-flow-tests`, and the [knowledge base](#knowledge-base) after `update`.

```text
uv run --locked --project approvals python agents/test_cases/write.py ai-test-flow-tests/specs/SPEC-003-name/spec.md
uv run --locked --project approvals python agents/test_cases/write.py ai-test-flow-tests/specs/SPEC-003-name/spec.md --new
```

| Start | What it does |
|---|---|
| The first one | **Draws additional cost**, at most `usd_per_draft` in the section `[test-cases]` of [config.toml](config.toml). Writes cases for all criteria that have none |
| Again | Free. Shows the same draft, and says if the spec or `test-cases.md` changed since then |
| Then the number of a case, for example `TC-003` | **Draws additional cost**, at most `usd_per_change`, and asks you first. Changes this one case as you say in any language, shows the difference, and lets you keep it or take it back |
| Then `y` | Free. Shows what is added, asks once more, and writes `test-cases.md` next to the spec. Nothing is committed |
| With `--new` | **Draws additional cost.** Writes a new draft for all criteria that have no case yet |
| With `--measure` | **Draws additional cost.** Hides the approved cases of this spec from the AI, to compare both |

- **What you see:** questions and open objections first, then the step that proves each criterion and one fault that it would notice. The whole table is in `draft.md`; its path is shown.
- **Only the case you name can change.** Code puts it into the draft. A new AI session reviews it, and it goes back once at most. If a correction was not reviewed again, you are told.
- **If your wish does not fit the spec,** the case stays, and you read what the spec has to say first.
- **Nothing is overwritten.** Existing text stays as it is. If the spec, `test-cases.md` or a number on `main` changed in the meantime, nothing is written.
- **A criterion with only a question** does not stop you from writing the other cases. But the checks refuse the pull request until it has a case. Make the spec clearer, then use `--new`.
- **How it works:** one AI session writes the cases. Code checks form, numbers, references and API addresses. A new session tries to refute them. Problems go back at most twice.
- **What the AI gets:** the `main` branch of the test repository with your spec, the rules of our harness, the API addresses of Chatwoot v4.20.3, and up to `passages` passages of the knowledge base. It can only read this copy.
- **First results:** 8 of 10 faults would be noticed, for $1.33 and $2.56. One step did not match Chatwoot. One change cost $0.41. [Results](../docs/features/008-test-cases/results.md)
- **Expected results come only from your spec.** Code cannot prove that. The reviewer looks for it, and you decide.
- Each draft leaves a folder in `agent-runs/test-cases/`, with cases, requests, answers, time and cost. It stays on your computer.

**Before each update of Claude Code,** build the image and repeat the free check that the AI cannot read its own sign-in. Every line must start with `ok`:

```text
docker build -t ai-test-flow-root-cause agents
docker run --rm --network none --cap-drop ALL ai-test-flow-root-cause python -m test_cases.check_reading
```
