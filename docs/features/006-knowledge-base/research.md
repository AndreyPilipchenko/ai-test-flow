# Research: how to validate search and answers

Read on 2026-12-28. The pages of rows 1, 3 and 5 were read as far as they concern us; the two papers only in part.

| # | Source | What it says | What we do |
|---|---|---|---|
| **1** | [Anthropic, Contextual Retrieval](https://www.anthropic.com/engineering/contextual-retrieval) | Below 200,000 tokens, "you can just include the entire knowledge base in the prompt". In their test, a right passage was missing from the first 20 in 5.7% of cases, and in 2.9% with meaning search, word search and added context together | Measure on our own questions before adding meaning search |
| **2** | [UAEval4RAG](https://arxiv.org/html/2412.12300v3) | Six kinds of questions that cannot be answered, among them unclear ones, wrong assumptions and subjects that are not in the sources. No setting was best everywhere | 10 questions without an answer, of these three kinds. Also count wrong "not found", because a stricter prompt could cause more of them |
| **3** | [Ragas metrics](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) | Whether the right passages were found can be calculated from their numbers, without AI. Whether an answer is faithful to its passages is judged by an AI | Calculate what can be calculated. No new package for it: it is one division |
| **4** | [FaithJudge](https://arxiv.org/html/2505.04847v2) | An AI that judges faithfulness without examples from people reached less than 78% balanced accuracy | The owner judges 20 answers. An AI judge is only an extra number |
| **5** | [Slack, slash commands](https://docs.slack.dev/interactivity/implementing-slash-commands) | An app must confirm a command within 3 seconds. Own commands do not work inside threads | Confirm at once, answer later as a message in the channel |

## Size of our own sources

Counted on 2026-12-28, Markdown only, without stored evidence and the files of Claude Code and Spec Kit:

| Source | Files | Words |
|---|---|---|
| Documentation of this repository | 75 | About 59,000 |
| Test repository, nearly all of it harness manuals | 168 | About 190,000 |

Our own documentation alone would probably fit below the 200,000 tokens of row 1. We search anyway: sending everything with every question would cost more each time, the help center comes on top, and a short list of passages makes each source easy to check. The validation can show if this is wrong.

## Not known yet

- How large the help center is. The first sync measures it.
- Whether meaning search helps with our questions. FR-021 decides it by numbers.
- How well quotes show that a source supports a statement. Code can check that a quote exists, but not that it means what the statement says. That is why the owner judges 20 answers.
