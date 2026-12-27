# Contract: messages between watcher and bot

Both programs run on the owner's computer and share one ignored folder, `agent-runs/inbox/`. The bot's container sees only this folder.

## From the watcher: `<id>.json`

| Field | Content |
|---|---|
| `id` | Made by the watcher, unique, only letters, digits and `-` |
| `kind` | One of the kinds below |
| `run` | Number of the test run. 0 for `stats`, which belongs to no single run |
| `finding` | Number of the finding, if there is one |
| `text` | What the owner reads. Already redacted |
| `fingerprint` | SHA-256 of the draft folder's files, only for `analysis` |

| `kind` | Meaning | Buttons |
|---|---|---|
| `alert` | Application not healthy, or evidence missing | Rerun |
| `known` | Every failure has a finding | None |
| `question` | More than three new failures, or nothing could be analysed | Investigate, Rerun |
| `remaining` | Some tests are analysed and some are left, for example at the cost limit | Investigate |
| `analysis` | Finished analysis | Continue, Request changes, Cancel, Rerun |
| `notice` | Result of an earlier answer | None |
| `stats` | Answer to `/stats` | None |

The bot takes the buttons from this table, never from the file. A file with an unknown kind, a missing or unknown field, a secret or more than 1 MB is not shown; the bot reports only its name and the reason. The bot adds the link to the run itself.

A button is offered only once something acts on it: Request changes is built, but stays hidden until the watcher can act on it (T044). The answer to `/stats` is shown only to the owner.

**Rerun** is not answered here. The bot looks for the waiting step of `rerun.yml` for the same run and answers GitHub, see [approval.md](./approval.md). If there is none, the button is left out. GitHub needs a moment after a failed run, so the bot holds an `alert` or a `question` back for up to 2 minutes until the step waits. The other buttons stay after Rerun was pressed.

## From the bot: `<id>.answer.json`

| Field | Content |
|---|---|
| `id` | The message that was answered. For `investigate` from a request to close a bug, `retest-<run>`, so that it works once for each run. For `/stats`, a new one that the watcher uses for its message too, so that it answers once. For changes to a request on GitHub, a new one |
| `answer` | `investigate`, `continue`, `keep-private` (the button Cancel), `change-text`, `analyse-again` or `stats` |
| `finding` | For `stats`: the number, or empty for the last analysis. For the two change answers: the number |
| `note` | Only for the two change answers: what the owner wrote |
| `run`, `cases` | Only for `investigate` from a request to close a bug: the retest and its tests without a finding |
| `fingerprint` | Copied from the message that was shown, if it had one |
| `time` | When the owner pressed |

- The bot checks the Slack user ID before it writes an answer.
- After a message was shown, the bot adds an empty file `<id>.json.shown`, so that a restart does not show it again.
- An answer file is written once and never replaced. The first press counts. If publishing fails after Continue, the watcher sends a new `analysis` message with a new `id`.
- While the watcher runs, it renews the empty file `watcher.alive` every 5 seconds, and removes it at the end. If the file is missing or older than 2 minutes, the bot stores neither Investigate from a request to close a bug nor `/stats`, and says that the watcher is not running.
- Before the bot opens the window of Request changes, and again after Send, it counts the stored `change-text` and `analyse-again` answers for the finding. After three, it refuses. A request whose new analysis was cancelled counts too. Answer files are therefore never deleted.
- For a request on GitHub, the bot stores the note only after GitHub confirmed the rejection. If GitHub does not, or the file cannot be written, the owner gets the note back in Slack, visible only to them.
- Files are written under another name first and then renamed, so that nobody reads half a file.

## What the watcher does with an answer

1. It accepts only an answer that fits an open message of its own. `/stats` is one exception, because it changes nothing. The second is `investigate` with a `run`: the watcher reads that run from GitHub itself and accepts it only under the rules for a failed run. The third is a change to a request on GitHub: the fingerprint is then the one of that preview, and the watcher accepts it only for a finding it published itself and after GitHub shows that request as rejected.
2. For `continue`, it calculates the fingerprint of the draft again. If it differs, nothing is published, and a new message follows.
3. It acts, sends a `notice`, and writes the answer to the run record. If it is stopped in between, it repeats the work after its next start. A branch with the same draft is used again, and one with another draft is never replaced.
4. After `continue`, the leading cause decides: unknown leads to a request for a task, otherwise a product defect among the causes leads to a request for a bug. For other causes only the branch is made.
