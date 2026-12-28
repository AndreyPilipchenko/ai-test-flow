# 0008: Word search with a made-up answer, no meaning search

- **Date:** 2026-12-28
- **Status:** accepted when this pull request is merged

## Decision

The knowledge base searches for words only. Claude first writes a short made-up answer, and its words are searched together with the question. Meaning search is not added.

## Why

A right place was among the 30 passages that Claude gets, for the 40 questions of [questions.json](../../agents/knowledge/questions.json) that have an answer:

| Search | Questions |
|---|---|
| Question alone, word search | 30 |
| **With Claude's made-up answer, word search** | **39** |
| The same, with meaning search added | 38 |

Meaning search had to find 4 more than the search as built (FR-021 of [spec 006](../features/006-knowledge-base/spec.md)). It found one less, and would need a package and a model of its own. All numbers: [research](../features/006-knowledge-base/research.md)

## Limits

- 40 questions, most of them drafted by Claude and checked by the owner. One question more or less means nothing.
- Only small models on the owner's computer were tried for meaning search, no paid ones.
- The free command `search` has no made-up answer. It finds a right place among the first five for only 20 of the 40.

Look at this again if answers often say "no information" although the text exists.
