# Research: Approvals in Slack

Tried on 2026-12-26 with a temporary workflow on `main` of `ai-test-flow-tests`, the three GitHub Apps and the Slack app of [quickstart.md](./quickstart.md). **All five questions of the plan were answered with yes**, so the design stays as planned.

| # | Question | Answer | Seen |
|---|---|---|---|
| **1** | Can our own app release a waiting step in a personal, public repository? | Yes | [Approved](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51871011749): continued. [Rejected](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51871021257): the waiting job ended as failed. A second answer was refused (422) |
| **2** | Can the workflow read who decided, with the comment? | Yes | The run read the app's name, the decision and the complete comment with 64 characters of fingerprint. `actions: read` is enough |
| **3** | Can the spec merger merge, but only through a pull request? | Yes | [One run](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51872532112): the direct push was refused by the rules of `main` (422), then [#15](https://github.com/AndreyPilipchenko/ai-test-flow-tests/pull/15) was merged by the app |
| **4** | Can a workflow wait after a failed run, without changing that run? | Yes | [Checks](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51871014329) failed on v4.20.0. [The trial](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/51871289941) started by itself and waited. Result and time of the failed run stayed the same |
| **5** | Can the agent bot start a waiting request with the rights it has? | Yes | `repository_dispatch` with `contents: write` started the workflow from `main`. The agent bot's own answer to it was refused (403) |

**Slack**: a button and `/stats` arrived through Socket Mode, without an open port and with the owner's user ID.

## Found on the way

| Finding | Consequence |
|---|---|
| The workflow can read the approver app, the administrator bypass and the allowed branches with its own token | The gate check of FR-014 needs no further key |
| GitHub accepts a webhook address that cannot exist | The approval bot needs no server |
| Two rulesets stop a merge by an app, not one | Both need the exception. The ruleset for checks gets none, so the merger cannot skip them |
| A new exception starts as "Always allow" | It must be changed to "For pull requests only", or this ruleset does not stop a direct push |
| `create-github-app-token` 3.5.0 calls `app-id` deprecated | `approve-spec.yml` uses `client-id` |

## The messages in Slack

Tried on the same day with the bot, real Slack and simulated GitHub requests, using the texts of F-001 and SPEC-002.

| Finding | Consequence |
|---|---|
| Approve, a changed text, a long text in six messages, and old messages after a restart work as planned. The result arrives in the thread | None |
| The owner found long plain text hard to read and missed links to the files | The preview has sections, each quote has its address, and long parts are folded |
| Slack accepts folded `container` blocks and keeps them when a message is updated | No extra window is needed for details |

## The first real bug requests

On 2026-12-26, with the finding F-002 as a draft on its bot branch, real GitHub and real Azure DevOps.

| Request | Answer | Seen |
|---|---|---|
| [First run](https://github.com/AndreyPilipchenko/ai-test-flow/actions/runs/51969440836) | Approve | One new bug. The approval names the approver, and its fingerprint equals the one in the receipt |
| [Second run](https://github.com/AndreyPilipchenko/ai-test-flow/actions/runs/51969800471) | Reject | The write job ended before its first step, and there is no receipt |
| [Third run](https://github.com/AndreyPilipchenko/ai-test-flow/actions/runs/51976263593), with the question of FR-042 | Approve, Go back, Reject | GitHub got one answer, the rejection. Go back itself leaves no trace; the owner tried it |

| Finding | Consequence |
|---|---|
| The owner pressed Approve by accident, and one press was enough to create the bug | Approve asks once more (FR-042) |
| A draft copied from Windows into the agent container had only executable files, which Publish bug refuses. The owner's own push was used instead | `open-pr --draft` stores ordinary files |
| GitHub shows a rejected request as failed | None. The receipt and the approval show the difference |

## The first spec approval

On 2026-12-26, with a small change of SPEC-002 in [#18](https://github.com/AndreyPilipchenko/ai-test-flow-tests/pull/18) of the test repository.

| Question | Seen |
|---|---|
| Is exactly the shown commit merged, by the app, after Approve? | Yes, in [this run](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/52012934768). The files on `main` are the same as in the approved commit |
| Does the merge name the approval? | Yes. The [merge commit](https://github.com/AndreyPilipchenko/ai-test-flow-tests/commit/a5232c51ff48813898098edb4cfff3037504e8d5) has the approver, the fingerprint and the run. The fingerprint equals that of the stored preview |

| Finding | Consequence |
|---|---|
| For a few seconds after a press, nothing seemed to happen | The buttons disappear at once, and the message says that it waits for GitHub |

The refusals of SC-004, tried with the throwaway pull request [#19](https://github.com/AndreyPilipchenko/ai-test-flow-tests/pull/19). Nothing was merged:

| Case | Seen |
|---|---|
| A new commit after the message, then Approve | [Refused before the merge](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/52014036190), because the fingerprint no longer fits. The checks of the new commit had passed |
| The same change with a test. Its check failed for that reason | [Stopped before the message](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/52014889983), because of the failed check. The rule for other files was not reached |
| The same change with a deleted file. All checks passed | [Stopped before the message](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/52015786201), because of the deleted file |

In the first case, the buttons disappeared at once after the press.

`/stats`, tried in real Slack on 2026-12-27 with the bot and watcher of T036:

| Typed | Seen |
|---|---|
| `/stats` and `/stats F-002` | The statistics of the last analysis and of F-002, sent 7 to 13 seconds after the question |
| `/stats F-099` | An answer that no analysis is stored |
| `/stats hello` | How to use the command, at once |

The owner saw all answers marked as visible only to them.

Rerun, tried on 2026-12-27 with real runs, the real AI and one hidden finding, so that a failure counted as new:

| Step | Seen |
|---|---|
| [Checks v4.20.0](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/52148947412) fails | [The rerun](https://github.com/AndreyPilipchenko/ai-test-flow-tests/actions/runs/52149267388) was started by GitHub and waited |
| The analysis arrives in Slack | It offers Rerun next to the watcher's buttons |
| The owner presses Rerun | Only that button disappears. The workflow accepts the fingerprint, then runs the same version and commit once. The same two tests fail with the same errors |
| The rerun ends | Its result arrives in the thread of the message |
| The failed run afterwards | Still attempt 1 and failed, with the same time of the last change |
| Publish bug, preview only, with the rerun as retest | Refused, because it is a rerun |

The window of Request changes, tried in real Slack on 2026-12-27 with a temporary script, without GitHub and AI:

| Step | Seen |
|---|---|
| Request changes, then Go back | The window opened in 0.3 seconds. Closing it was reported, and nothing was sent |
| A note with a planted secret, then Send | The bot refused it, and the same window stayed open for another try |
| Another choice and note, then Send | Choice, note, the owner's user ID and the message it belongs to arrived together |

Request changes, tried on 2026-12-27 with real Slack, real GitHub and the real AI. The finding was F-003, a deliberate duplicate of a filed bug, so nothing was approved:

| Step | Seen |
|---|---|
| Change the text, in a [request to file the bug](https://github.com/AndreyPilipchenko/ai-test-flow/actions/runs/52156701214) | GitHub shows the request as rejected. The new version has another title and one changed step, as the note asked. Every other file is the same. One round, 9 seconds, $0.04 |
| Analyse again, under the new version, with a note that claims another cause without evidence | The cause stays a product defect, probable, and the text says that nothing in the evidence supports the claim. The review did not get the note. One round, 19 seconds, $0.59 |
| Cancel under the newest version | Nothing was published or deleted |
| The same version offered again, then Continue | It follows the earlier version as a second commit on the bot branch. Both notes stay out of it. [A new request](https://github.com/AndreyPilipchenko/ai-test-flow/actions/runs/52158192742) waited |
| Reject | The write job ended before its first step |

| Finding | Consequence |
|---|---|
| Analyse again writes the text of the bug new, so an earlier change of the wording was lost without a word | The message names the old and the new title, and says that the text is new |
| A blank line and part of an indent of the first note were missing in what the bot received | None. It is not known whether copying or Slack removed them |

The last checks of SC-003 to SC-006, FR-004 and FR-016, on 2026-12-27:

| Check | Seen |
|---|---|
| The approval bot's key tries to make a branch, create a file, start a workflow and send an event in both repositories, and to merge a closed pull request in the test repository | GitHub refused all nine attempts (403). GitHub lists its rights as: read Actions and metadata, write deployments |
| Planted links, mentions, formatting, emoji, a button and a hidden character, in a simulated request in real Slack | All shown as plain text, with only the bot's own buttons |
| A planted secret, in a simulated request in real Slack | A warning without the secret and without buttons |
| An unknown waiting step, simulated, in real Slack | A warning without buttons |
| The rules for `main` in this repository, read from GitHub | Only the repository admin role, which is the owner, may bypass them, and only in a pull request. No app is on the lists |
| The agent bot's key answers a waiting step | Refused (403) in row 5 of the first table, in the trial environment |

## Not tested

- **A rerun that passes.** Both failures of the trial are real bugs, so only the bot's tests cover the message about intermittent behaviour. The owner accepted this on 2026-12-27; the first real unstable test can show it.
- **A draft pushed by the agent bot.** Its first push was refused, because the branch existed already.
- **A press by a real second Slack user.** The workspace has only the owner. The bot's tests cover another user ID. The owner accepted this on 2026-12-27.
- **A second press in real Slack.** The buttons disappear after the first one, so only the bot's tests cover it.
- A merge by the spec merger with a failed check. The refused push shows that the rule for checks applies to the app; in the trial of SC-004, our own script stopped the request before that rule was needed.
- Analyse again from a request on GitHub. The trial used it under an analysis. The way through GitHub is the same as for Change the text.
- A new version that is cancelled, or stopped in between, with the real AI. The tests cover both.
- What happens after 30 days without an answer. GitHub's documentation says that the job fails.
