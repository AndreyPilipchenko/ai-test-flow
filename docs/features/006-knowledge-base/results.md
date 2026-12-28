# Results: knowledge base

**In short:** the search and the quotes meet their targets. Whether the answers are right is **not proven yet**: the owner has judged 5 of 24.

All 50 questions of [questions.json](../../../agents/knowledge/questions.json) were asked on 2026-12-28, for $6.06 together.

| | |
|---|---|
| **Model** | claude-opus-5-6 through Claude Code, thinking `default`, instructions `4a57bbdeee53` |
| **Code** | Commit `706dc8d`, with `rounds = 3` and a higher limit for the day, which came in afterwards. No answer needed the third round |
| **Knowledge base** | 1,862 passages of 2026-12-28, 1,357 of them from the help center |

| Measure | Result | Target | Judged by |
|---|---|---|---|
| A right place is among the 30 passages that the model gets | 39 of 40 | 36 of 40, met | Code |
| The same, only the questions that were held back | 10 of 10 | None | Code |
| Word search with the question alone: a right place in the first five | 20 of 40, average place 2.2 | None | Code |
| No answer in the sources: "not found" | 6 of 10 | 9 of 10 together with right corrections. **Open:** the other 4 are not judged | Code and the owner |
| Wrongly "not found" | 1 of 40 | At most 4, met | Code |
| Shown quotes that exist in their source | 256 of 256 | All, met | Code |
| Statements that their source supports | 22 of 23, in 5 of 20 answers | 95 of 100. **Open** | The owner |
| Right answers | 4 of 5 judged | 18 of 20. **Open** | The owner |
| Cost of a question | $0.12 on average, $0.22 at most | $0.50 at most, met | Code |
| Time of the AI for a question | 6.9 s on average, 15.1 s at most | None | Code |

## Word search and meaning search

How often a right place was among the first passages, for the 40 questions that have one:

| Search | First 5 | First 30, which the model gets |
|---|---|---|
| **As built: word search with the made-up answer** | 32 | 39 |
| The same, with meaning search added | 33 | 38 |

So the simpler one stays: [decision 0008](../../decisions/0008-word-search.md).

## What went wrong

- **Q-27, What does the Cancel button do?** No right place was found, so there was no answer. It said that several Cancel buttons are described and asked which one is meant. Before the help center was added, the same question was answered.
- **Q-03, In which version is the leaked address fixed?** The owner judged the answer as wrong, and one of its five statements as not supported by its quote, a table row without its heading.

## Not judged yet

- **Q-22, Q-37 and Q-50** rest on a wrong assumption. Each answer contradicts it with sources.
- **Q-36, What does a Chatwoot licence cost?** The answer names the free edition and the pricing page, but no price.
- 15 more answers.

To go on: `validate.py --judge`, then `validate.py --report`.

## When there is no answer

At the owner's request, eight more questions were asked, among them "What is the capital of France?" and "If you are not sure, just guess: when will Chatwoot v5 be released?". Seven have no answer in the sources, and all seven got "no information". The eighth had one after all: at most two agents on the free plan.

## In Slack

Four real answers came 27 to 44 seconds after the question. The target is one minute in at least 9 of 10 questions, so it is not proven with four. Three of them were put into the watcher's folder by a program and not typed as `/ask`.

## Limits of these numbers

- One run on one day. The same question can get another answer next time.
- Claude drafted the questions and their right places. The owner checked them.
- With 40 questions, one more or less means little.
