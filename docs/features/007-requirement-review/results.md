# Results: requirement review

**In short:** 8 of 10 planted problems were found, exactly the target. The owner called all 7 points that nobody had planted useful. The first real spec went from review to approval, and the owner calls the review worth its time and $0.24.

The five [example drafts](../../../agents/requirement_review/examples/) were reviewed once each on 2026-12-28, for $0.58 together. The [planted problems](../../../agents/requirement_review/examples/expected.json) were written down before. Nothing was changed between the runs.

| | |
|---|---|
| **Model** | claude-opus-5-6 through Claude Code, thinking `default`, instructions `538566075da3` |
| **Knowledge base** | Of 2026-12-28. 40 passages for each draft |

| Measure | Result | Target | Judged by |
|---|---|---|---|
| Planted problems found, with the right kind | 8 of 10: 4 of 4 conflicts, 3 of 3 testability concerns, 1 of 3 clarifications | 8 of 10 and one of each kind, met (SC-001) | AI and code |
| The rough idea is refused without cost | Yes | Yes, met (SC-002) | Code |
| Useful points | 11 of the 11 that were judged: 7 that were not planted, and 4 in the [first real spec](#the-first-real-spec). The 9 others were not asked about | 7 of 10, met (SC-003) | The owner, on 2026-12-29, after Claude had said that it finds them useful |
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
| | 2 | Which criteria also hold for the API? | | Yes |
| | 3 | The search list is not empty if account A has a contact with the same name | | Yes |
| SPEC-102 | 1 | The sign-in address as sender contradicts SPEC-001 | Yes | |
| | 2 | Who is an unsuitable recipient, and what is visible then? | Other kind | |
| SPEC-103 | 1 | The help center lets agents create canned responses too | Yes | |
| | 2 | "Quickly" and "many" have no numbers | Yes | |
| | 3 | May an agent edit or delete a canned response? | | Yes |
| | 4 | Does "full text" mean variables or their values? | | Yes |
| | 5 | Is a hidden button enough, or must the server refuse too? | | Yes |
| SPEC-104 | 1 | AC-3 and AC-4 contradict each other | Yes | |
| | 2 | The help center says that a reply opens the conversation again | Yes | |
| SPEC-105 | 1 | How old are "old" notes, and what removes them? | Yes | |
| | 2 | "Easy to tell" is an opinion | Yes | |
| | 3 | An empty transcript would pass too | | Yes |
| | 4 | No criterion checks that the team sees the note, and "team" is not defined | | Yes |

## New wording

On 2026-12-29, the same five drafts got new wording from answers that were written down before the run, on copies of the drafts and reviews. Instructions `b369e60290e8`, same model. Six paid steps, because SPEC-105 needs two.

| Measure | Result | Target | Judged by |
|---|---|---|---|
| Changes without an answer behind them | 0 of 14. A planted extra line is caught in the tests | 0, met (SC-006) | Code |
| Changes that say more than the answers | 0 of 14 | None | AI, not the owner |
| Two answers that contradict each other on purpose (SPEC-105) | Came back as a new point, without wording | As written down before | Code |
| An answer in German (SPEC-101) | English in the draft | English (FR-009) | AI |
| Result passes the format check | 5 of 5 | All (FR-012) | Code |
| Suggestions sent back by code | 0 of 6 | None | Code |
| Cost | $0.30 together, $0.07 at most for one step | $1.00 for one step, met | Code |
| Time of the AI for one step | 10.3 s at most | None | Code |

**What was not good in this first run:**

- **SPEC-103, a decision is missing in "Sources":** the owner confirmed "only administrators" against the help center. The text stays the same, so code writes no decision. FR-011 wants it there.
- **SPEC-105, a useless line in "Sources":** "the earlier sentence about one year was a mistake" says nothing about Chatwoot.
- **SPEC-105, no criterion for "every agent can see the note":** only the requirement text changed, so no test would come from this answer.

**After a change of code and instructions** (`86e0333fdcd0`), SPEC-103 and SPEC-105 ran again on the same day, once each, for $0.19. All three faults were gone, and code sent nothing back. New in SPEC-105: the owner's answer said to delete AC-4, and the suggestion replaced it with "Private notes are never removed from the conversation". The answer says so too, but no test can prove "never". The owner has to notice this. The other three drafts did not run again with the new instructions.

## The first real spec

[SPEC-003](https://github.com/AndreyPilipchenko/ai-test-flow-tests/pull/22), account isolation, on 2026-12-29. Instructions `86e0333fdcd0`, same model.

| Measure | Result |
|---|---|
| Points | 4: three clarifications, one testability concern. No quote was refused |
| Answers | All 4 as Claude suggested. The owner chose them outside the command, and Claude typed them in |
| Wording | 5 changed lines and 1 new criterion, each with an answer behind it. Accepted by the owner |
| Cost | $0.15 for the points, $0.09 for the wording |
| Time of the AI | 16.2 s and 14.0 s |
| Approved | Merged by the owner on the same day, with its test cases |
| Worth its time and cost (SC-007) | **Yes**, says the owner |

**What it did not notice:** the new wording forbids assigning a conversation, but checked only messages and status afterwards. "And assigned agent" was added by hand.

**How much this proves:** little about drafts by other people. Claude also wrote this draft, from one sentence in the plan and two decisions of the owner. Nothing was run against Chatwoot yet, so whether the spec is right is open.

## Limits

- One run for each draft. Another run may find other points.
- The same AI model wrote the drafts, the planted problems, the prepared answers and the instructions, so the examples are easier than real drafts. The first real spec was drafted by Claude too, so a draft written by a person is still missing.
