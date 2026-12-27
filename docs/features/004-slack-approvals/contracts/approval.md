# Contract: one approval

Used by `publish.yml`, `approve-spec.yml`, `rerun.yml`, the Slack bot and later the website. Messages of the watcher have [their own contract](./local-messages.md).

## Preview

The preview job saves one file, `preview.json`, as the artifact `preview`:

| Field | Content |
|---|---|
| `kind` | `file-bug`, `close-bug`, `create-task`, `merge-spec` or `rerun` |
| `source` | Finding, number of the pull request, or number of the failed run |
| `commit` | Commit of the draft or pull request, or of the tests in the failed run |
| `title` | Title of the bug or task, of the pull request, or of the failed run |
| `text` | The exact text that will be written. For a spec: every added and removed line, with file names. For a rerun: version, commit and tests that will run |
| `context` | What helps to decide, as a list of sections, see below. May be empty |
| `references` | Numbers like `AC-1`, `TC-001`, `SPEC-001` or `F-001` with the address of their text. The bot links these words wherever they appear |
| `links` | Names with their addresses, as an object. Built by the workflow, never taken from a draft. Only addresses on GitHub under the owner's account |
| `investigate` | Failed test cases of the retest without a finding, as a list. Empty for every kind except `close-bug`. The bot offers Investigate only if it is not empty, and takes the number of the retest from the link `Retest` |

All fields are required, and all except `context`, `references`, `links` and `investigate` are text. The bot refuses a preview with another field, because it could not show it, or with more than 1 MB.

**A section** has a `title` of at most 100 characters, `folded` (true or false) and `items`. **An item** has four texts, and at least one is not empty: `text`, `quote`, and `name` with `link` for the place it comes from. Name and link are both given or both empty. Folded sections are closed until the reader opens them.

For a finding, the workflow builds: each cause with its type and confidence, what the test reported, the proof or the missing check, quotes for and against it (folded), doubts (folded), and all logs and evidence files (folded). Addresses name the commit of the draft, so they keep showing what was approved.

**Fingerprint**: SHA-256 of the whole file. A change in any field, also in `context`, needs a new approval.

## Before the bot shows buttons

The run must
- belong to a known pair of repository, workflow file and environment,
- run the workflow file of `main`,
- have been started in one of the ways below,
- be waiting now, with exactly one `preview` artifact.

| Kind | Started by |
|---|---|
| `file-bug`, `create-task` | The owner by hand, or the agent bot with `repository_dispatch` after Continue |
| `close-bug`, `merge-spec` | The owner by hand |
| `rerun` | GitHub, after a failed run of Checks that the owner started by hand on `main` |

The message names who started the request. A request of the agent bot does not prove that Continue was pressed.

## Decision

The bot calculates the fingerprint of the file it showed. It answers GitHub with `approved` or `rejected` and this comment:

```text
Approved in Slack by <GitHub name of the owner>. Fingerprint: <64 characters>
```

A `rerun` gets no message of its own. The watcher's message about the failed run shows its title, text, commit and fingerprint and offers the button Rerun, see [local-messages.md](./local-messages.md). So its `source` is the number of that run, and its `context` and `links` are empty.

The button Rerun answers `approved`. There is no reject button; an unanswered step ends after 30 days.

Request changes answers `rejected` with the same comment. The note is not sent to GitHub.

The Slack user ID stays in the bot's settings and is never published.

## Before the waiting job does anything

1. The environment has the approval bot as its only approver, allows only `main`, and administrators cannot skip it.
2. This run has exactly one approval for this environment, given by the approval bot.
3. The job builds the preview again. Its fingerprint equals the one in the comment.

If any point fails, nothing is written or repeated, and the run says why.

## Settings

| Name | Where |
|---|---|
| Slack bot token, Slack app token, owner's Slack user ID, channel | `.env` on the owner's computer |
| App ID and key of the approval bot | `.env` on the owner's computer |
| Client ID and key of the spec merger | Environment `spec-approval` of `ai-test-flow-tests` |
| Nothing | Environment `rerun` of `ai-test-flow-tests` |
| Azure DevOps key | Environment `azure-devops`, unchanged |
