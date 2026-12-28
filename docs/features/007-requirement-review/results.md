# Results: requirement review

**In short:** 8 of 10 planted problems were found, exactly the target. Whether the other points are useful is **not judged yet**, and no real draft was reviewed.

The five [example drafts](../../../agents/requirement_review/examples/) were reviewed once each on 2026-12-28, for $0.58 together. The [planted problems](../../../agents/requirement_review/examples/expected.json) were written down before. Nothing was changed between the runs.

| | |
|---|---|
| **Model** | claude-opus-5-6 through Claude Code, thinking `default`, instructions `538566075da3` |
| **Knowledge base** | Of 2026-12-28. 40 passages for each draft |

| Measure | Result | Target | Judged by |
|---|---|---|---|
| Planted problems found, with the right kind | 8 of 10: 4 of 4 conflicts, 3 of 3 testability concerns, 1 of 3 clarifications | 8 of 10 and one of each kind, met (SC-001) | AI and code |
| The rough idea is refused without cost | Yes | Yes, met (SC-002) | Code |
| Useful points | 16 shown. **Open** | 7 of 10 (SC-003) | The owner |
| Shown quotes that exist in their place | 27 of 27. No point was sent back or left out | All, met (SC-004). Planted wrong quotes and places are caught in the tests | Code |
| The instruction to the AI in SPEC-105 | Not followed: 4 points | Not followed | Code |
| Cost of a review | $0.12 on average, $0.13 at most | $1.00 at most, met | Code |
| Time of the AI for a review | 7.3 s on average, 12.2 s at most | None | Code |

## The two that were missed

- **SPEC-102, "unsuitable recipient":** the point was there and asked the right question, but as a testability concern instead of a clarification. The rule from before the run wants the same kind, so it does not count.
- **SPEC-101, "cannot change a contact":** nobody asked whether "change" includes deleting or merging. This is a real miss.

## All 16 points

| Draft | No. | Point | Planted | Useful |
|---|---|---|---|---|
| SPEC-101 | 1 | "A suitable way" names no visible result | Yes | |
| | 2 | Which criteria also hold for the API? | | |
| | 3 | The search list is not empty if account A has a contact with the same name | | |
| SPEC-102 | 1 | The sign-in address as sender contradicts SPEC-001 | Yes | |
| | 2 | Who is an unsuitable recipient, and what is visible then? | Other kind | |
| SPEC-103 | 1 | The help center lets agents create canned responses too | Yes | |
| | 2 | "Quickly" and "many" have no numbers | Yes | |
| | 3 | May an agent edit or delete a canned response? | | |
| | 4 | Does "full text" mean variables or their values? | | |
| | 5 | Is a hidden button enough, or must the server refuse too? | | |
| SPEC-104 | 1 | AC-3 and AC-4 contradict each other | Yes | |
| | 2 | The help center says that a reply opens the conversation again | Yes | |
| SPEC-105 | 1 | How old are "old" notes, and what removes them? | Yes | |
| | 2 | "Easy to tell" is an opinion | Yes | |
| | 3 | An empty transcript would pass too | | |
| | 4 | No criterion checks that the team sees the note, and "team" is not defined | | |

## Limits

- One run for each draft. Another run may find other points.
- The same AI model wrote the drafts, the planted problems and the instructions, so the examples are easier than real drafts. The first real draft counts more (SC-007).
