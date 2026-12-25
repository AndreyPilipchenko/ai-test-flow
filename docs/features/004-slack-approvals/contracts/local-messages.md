# Contract: messages between watcher and bot

Both programs run on the owner's computer and share one ignored folder, `agent-runs/inbox/`. The bot's container sees only this folder.

## From the watcher: `<id>.json`

| Field | Content |
|---|---|
| `id` | Made by the watcher, unique, only letters, digits and `-` |
| `kind` | One of the kinds below |
| `run` | Number of the test run |
| `finding` | Number of the finding, if there is one |
| `text` | What the owner reads. Already redacted |
| `fingerprint` | SHA-256 of the draft folder's files, only for `analysis` |

| `kind` | Meaning | Buttons |
|---|---|---|
| `alert` | Application not healthy, or evidence missing | Rerun |
| `known` | Every failure has a finding | None |
| `question` | More than three new failures, or tests left at the cost limit | Investigate, and Rerun if nothing was analysed yet |
| `analysis` | Finished analysis | Continue, Keep private, Rerun |
| `notice` | Result of an earlier answer | None |
| `stats` | Answer to `/stats` | None |

The bot takes the buttons from this table, never from the file. A file with an unknown kind, a missing field or more than 1 MB is not shown; the bot reports only its name.

**Rerun** is not answered here. The bot looks for the waiting step of `rerun.yml` for the same run and answers GitHub, see [approval.md](./approval.md). If there is none, the button is left out.

## From the bot: `<id>.answer.json`

| Field | Content |
|---|---|
| `id` | The message that was answered. For `/stats` a new one |
| `answer` | `investigate`, `continue`, `keep-private` or `stats` |
| `finding` | Only for `stats`: the number, or empty for the last analysis |
| `fingerprint` | Copied from the message that was shown |
| `time` | When the owner pressed |

- The bot checks the Slack user ID before it writes an answer.
- An answer file is written once and never replaced. The first press counts. If publishing fails after Continue, the watcher sends a new `analysis` message with a new `id`.
- Files are written under another name first and then renamed, so that nobody reads half a file.

## What the watcher does with an answer

1. It accepts only an answer that fits an open message of its own. `/stats` is the exception, because it changes nothing.
2. For `continue`, it calculates the fingerprint of the draft again. If it differs, nothing is published, and a new message follows.
3. It writes the answer to the run record, then acts, then sends a `notice`.
