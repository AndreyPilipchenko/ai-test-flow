# Results: test case writing

**In short:** the cases would notice 8 of 10 faults, exactly the target, for $3.89 together. In the [first real use](#the-first-real-use), three cases were merged after one correction, and the owner calls the agent worth its $1.72. For SPEC-003, Claude finds them better than the approved ones, but the owner has not compared them, so this target is open. One expected result does not match Chatwoot.

One run for each spec on 2026-12-29, with `--measure`. The [faults](../../../agents/test_cases/examples/faults.md) were written down and accepted by the owner before. Everything about faults was judged by Claude by reading. None of the cases in this part was run against Chatwoot.

| | |
|---|---|
| **Model** | claude-opus-5-6 through Claude Code, thinking `default`, instructions `0e1e4433b614` |
| **Tests and harness** | Commit `d8546cf` of the test repository |
| **Knowledge base** | Of 2026-12-29. 40 passages for each spec |

| Measure | SPEC-003 | SPEC-107, made up | Target |
|---|---|---|---|
| Faults noticed | 4 of 6 | 4 of 4 | 8 of 10, met (SC-001) |
| Criteria covered or named as a question | 7 of 7 | 5 of 5. The criterion that cannot be tested came back as a question | All, met (SC-002) |
| A finding about the same part is used, and a step would notice it | Not planned | Yes, F-002, in step 6 | One spec, met (SC-005) |
| Compared with the approved cases by the owner | Not done, see below | No approved ones | **Open** (SC-003) |
| Open objections of the reviewer | None | 1, and it was wrong | None |
| Passages used | 2 of 40 | 5 of 40 | None |
| Cost | $2.56 | $1.33 | $4.00 at most, met |
| Time | 6.3 minutes | 1.5 minutes | 15 minutes at most, met |

Planted wrong references, missing criteria and made-up API addresses are caught in the tests (SC-004), also a change to a case that the owner did not name. The AI could not read outside its checkout, write or run anything in the free check with a fake AI service (SC-006). That a run reaches no other site was shown for the same container in earlier features and not repeated.

## Each fault

The case numbers are those of the draft.

| | Fault | Noticed by |
|---|---|---|
| 1 | A refused merge is carried out, the contact of account A is gone | **Missed.** TC-005 reads only the contacts of account B again |
| 2 | The separate conversation search finds account B | TC-008, step 2 |
| 3 | The empty contact page shows a phone number | TC-003, step 4 |
| 4 | The refusal names the assigned agent | **Missed.** TC-004, step 5 names contact data and messages, not the agent |
| 5 | A refused message is there | TC-006, step 7 |
| 6 | Everything is refused | TC-004, step 6 |
| 7 | The agent's name above each reply | SPEC-107, step 6 |
| 8 | Only the first agent is hidden | SPEC-107, step 6 |
| 9 | The private note is in the transcript | SPEC-107, step 7 |
| 10 | The replies are in the wrong order | SPEC-107, step 6 |

Both misses are gaps that reviewers had found in the trials. This time the reviewer did not see them.

## Compared with the approved cases of SPEC-003

The owner got both sets without names and left the decision to Claude. Claude had read the agent's cases before, and had helped to write the approved ones. So this is **not** the independent comparison that SC-003 asks for.

| | Approved | Agent |
|---|---|---|
| Faults noticed, of 6 | 3: numbers 1, 5 and 6 | 4: numbers 2, 3, 5 and 6 |
| Requests | "through the API", without addresses | Method and address of every request, checked by code |
| Search | "the same searches" | All six search addresses, with both accounts |
| Changes that come later | Not considered | Waits 5 seconds before it reads again |
| Weak point | Whoever runs it must know the API | One expected result that does not match Chatwoot |

Claude calls the agent's cases better, because another person can run them as they are. Together they are better than each alone: the approved ones read account A's contact again.

## What went wrong

- **A step that would fail on Chatwoot.** TC-009 expects status 404 from `bulk_actions` in account A for a conversation of account B. By the code of v4.20.3, read and not run, Chatwoot answers 200 and later changes only conversations of its own account. The agent followed the spec, which makes no exception, and asked the owner about exactly this. The step came only after an objection of the reviewer. So the agent found a gap in SPEC-003.
- **The reviewer did not know the questions.** It objected three times that nobody asked about the phone criterion, although the writer had. This cost two rounds. It gets the questions now. In the [one change](#one-change) after that, the objection did not come back.

## One change

The owner agreed to one paid change on 2026-12-30, on a copy of the SPEC-107 draft with a wish that Claude had suggested: "Check the sender of each reply separately in the HTML and in the text version of the email."

| Measure | Result | Target |
|---|---|---|
| What changed | Only step 6: four expected results instead of two, for both replies in both versions | Only what was asked, met |
| Proofs | Still point to the right steps | None |
| Review | No objection, nothing sent back | None |
| Cost | $0.41 | $1.50 at most, met |
| Time of the AI | 22 seconds | 5 minutes at most, met |

- **The limit fits.** One more round would have cost about $0.20. For a spec as large as SPEC-003, a call for a review cost up to $0.40, so three calls could come close to the limit. If it is reached, the changed case is kept and marked.
- **The false objection is gone.** The reviewer got the question about the phone criterion and did not object again. This is one run.
- **Accepting** was then tried on the same copy, without cost. The file was written, and the owner was told that AC-5 has no case.

After these runs, one sentence was added to the writer's instructions: what a spec lists as an open question is not decided.

## The first real use

On 2026-12-30 SPEC-003 got a new criterion, AC-8, for bulk actions and macros. The agent wrote TC-008 to TC-010 for it, and they were [merged](https://github.com/AndreyPilipchenko/ai-test-flow-tests/pull/25) on the same day.

| Measure | Result | Target |
|---|---|---|
| Rounds of changes | 1 | 2 at most, met (SC-008) |
| The owner's verdict | "Worth it" | Asked for (SC-008) |
| Cost | $1.72: $1.32 for the draft and $0.39 for the change | $4.00 and $1.50 at most, met |
| Time of the AI | About 3 minutes | 15 and 5 minutes at most, met |

- **This is a small case for SC-008:** one criterion in a spec that already had cases. The proof with a completely new spec is open.
- **One expected result was wrong.** TC-008 assigned a conversation of account B to a user of account B through the address of account A, and expected status 200. Chatwoot answers 422. The reviewer did not notice it. Only running the steps against Chatwoot did. After the change, all steps matched v4.21.0 and v4.20.3. They were run by a script of Claude. Since 2026-12-31 the three cases have Playwright tests, which pass on both versions.
- **A paid round was lost, about $0.22.** The writer also named AC-6, which its control steps prove, and code refused every criterion that already had a case. This is allowed now. The saved answer of that round passes the new check; no new paid run was made.

## Limits

- One run each. How much the results vary is not known.
- Claude wrote the faults, helped with SPEC-003 and judged the result.
- Whether the knowledge base makes the cases better was not measured. Only the made-up spec clearly used it.
- Of the agent's cases, only TC-008 to TC-010 were tried on Chatwoot, by hand and by tests. The drafts of the two measured runs were not.
