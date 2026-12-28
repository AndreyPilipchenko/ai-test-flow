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

## How others build it

Read on 2026-12-28, before the answers are built. Most papers are preprints, and their numbers come from other texts and other models.

| Question | What the sources say | What it means here |
|---|---|---|
| **In which order?** | [Microsoft](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/rag/rag-solution-design-and-evaluation-guide): test questions, passages, search, answers, and each step measured alone | As planned |
| **How long is a passage?** | [Best practices in RAG](https://arxiv.org/html/2407.01219): 256 to 512 tokens were most faithful (97.2 and 97.6), 2,048 clearly worse (80.4) | Ours have about 200 on average, at most about 400. No change |
| **Words or meaning?** | [BM25 Wins at Scale](https://arxiv.org/abs/2607.26497): word search 74.7 points, meaning search 58.1, on 1.7 million tokens of company documents. Its questions contain exact names, which helps word search. [Anthropic](https://www.anthropic.com/engineering/contextual-retrieval): both together are best | Try it on our questions, see below |
| **What if the question uses other words?** | [LLM-based Query Expansion Under Control](https://doi.org/10.1145/3848000.3850204): a model writes a short made-up answer, and its words are searched too. Better than letting it name keywords; more rounds bring little. It does not help on every collection | The cheapest answer to our main weakness |
| **How many passages does the model get?** | They disagree. Anthropic: 20 were better than 10 or 5. [RAGGED](https://arxiv.org/html/2403.09040v2): older models, also a small Claude, were best with fewer than 5. [Positional bias](https://arxiv.org/html/2505.15561v2): more than 10 is not worth it; the order hardly matters | Measure it with answers, not only with search |
| **How to avoid made-up answers?** | [Claude documentation](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations): allow "I don't know", quote word for word, drop a statement without a quote | FR-009 and FR-010 already ask for this |

## Tried on our questions

2026-12-28, 498 passages, the 23 questions that are not held back, only with models on the owner's computer. How often a right place was among the first passages:

| Way | First 5 | First 8 | First 30 | Needs |
|---|---|---|---|---|
| **Word search** | 16 | 19 | 21 | Nothing |
| Meaning search with word search (bge-small) | 17 | 20 | 22 | A package and a model of 0.07 GB |
| The same with bge-base, best of four models | 18 | 20 | 22 | A package and a model of 0.2 GB |
| Word search, sorted again by bge-reranker-base | 19 | 21 | 21 | A package, a model of 1 GB, 4 seconds |
| Word search with a made-up answer (Mistral 7B) | 15 | 17 | 23 | One short model call |
| Both word searches together | 17 | 19 | 22 | One short model call |

The differences are one to three questions, and many ways were tried on few questions, so none of them is proven better. Meaning search did not find enough more for FR-021. The comparison is repeated with all questions.

## 10 or 30 passages

2026-12-28, the 23 questions that were open then, real Claude, before the help center was added:

| | 10 | 30 |
|---|---|---|
| A right place among the passages | 20 | 22 |
| A right place cited in the answer | 20 | 20 |
| Wrongly "not found" | 0 | 0 |
| Cost of a question | About $0.06 | About $0.12 |

30 stays: it gives a right place more often, and the help center now takes some of the places. Whether the answers are right was not judged here.

## With the help center

First sync on 2026-12-28: 159 English articles, about 100,000 words, 1,357 passages beside our own 504. How often a right place for our own questions was among the first passages:

| Search | Questions | Without help center: first 5, first 30 | With it: first 5, first 30 |
|---|---|---|---|
| Question alone | 23 | 16, 21 | 13, 20 |
| Question with Claude's made-up answer | 15, all that have one so far | 14, 15 | 14, 15 |

So the help center disturbs the free `search`, but not the search behind an answer. Nothing was changed for it: the full validation decides.

## Meaning search with all 40 questions

2026-12-28, 1,862 passages with the help center, model bge-small on the owner's computer. The made-up answers came from Mistral 7B with our real prompt, because those of Claude cost money. How often a right place was among the first passages:

| Way | First 5 | First 10 | First 30 |
|---|---|---|---|
| Question alone, word search | 20 | 22 | 30 |
| Question alone, meaning search | 22 | 27 | 33 |
| Question alone, both | 24 | 27 | 32 |
| **With a made-up answer, word search (as built)** | 19 | 25 | 31 |
| As built, and meaning search of the question | 25 | 28 | 33 |

Meaning search finds 4 to 6 more in the first five, but only 2 or 3 more in the first 30, which the model gets. The larger bge-base gave nearly the same. FR-021 counts the first 30, so its 4 more are not reached here. No way reached 36 of 40. Mistral knows Chatwoot less well than Claude, so the decision waits for Claude's made-up answers from the full validation. Then this table is calculated again, free.

**Again with Claude's made-up answers** from the full validation, the same day:

| Way | First 5 | First 10 | First 30 |
|---|---|---|---|
| **As built: word search with the made-up answer** | 32 | 36 | 39 |
| Meaning search with the made-up answer | 27 | 32 | 36 |
| As built, and meaning search of the question | 28 | 33 | 38 |
| As built, and meaning search with the made-up answer | 33 | 34 | 38 |

Meaning search adds nothing to what the model gets. Decision: [0008](../../decisions/0008-word-search.md)

## Not known yet

- How well quotes show that a source supports a statement. Code can check that a quote exists, but not that it means what the statement says. That is why the owner judges 20 answers.
