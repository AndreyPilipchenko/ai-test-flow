# Contract: one approval

Used by `publish.yml`, `approve-spec.yml`, the Slack bot and later the website.

## Preview

The preview job saves one file, `preview.json`, as the artifact `preview`:

| Field | Content |
|---|---|
| `kind` | `file-bug`, `close-bug` or `merge-spec` |
| `source` | Finding, or number of the pull request |
| `commit` | Commit of the draft or pull request |
| `title` | Title of the bug, or of the pull request |
| `text` | The exact text that will be written. For a spec: every added and removed line, with file names |
| `context` | What helps to decide: causes, quotes and doubts, or the affected tests |
| `links` | Addresses built by the workflow, never taken from a draft |

**Fingerprint**: SHA-256 of the whole file. A change in any field, also in `context`, needs a new approval.

## Before the bot shows buttons

The run must
- belong to a known pair of repository, workflow file and environment,
- have been started by hand, by the owner, on `main`,
- be waiting now, with exactly one `preview` artifact.

## Decision

The bot calculates the fingerprint of the file it showed. It answers GitHub with `approved` or `rejected` and this comment:

```text
Approved in Slack by <GitHub name of the owner>. Fingerprint: <64 characters>
```

The Slack user ID stays in the bot's settings and is never published.

## Before the write job changes anything

1. The environment has the approval bot as its only approver, allows only `main`, and administrators cannot skip it.
2. This run has exactly one approval for this environment, given by the approval bot.
3. The job builds the preview again. Its fingerprint equals the one in the comment.

If any point fails, nothing is written, and the run says why.

## Settings

| Name | Where |
|---|---|
| Slack bot token, Slack app token, owner's Slack user ID, channel | `.env` on the owner's computer |
| App ID and key of the approval bot | `.env` on the owner's computer |
| App ID and key of the spec merger | Environment `spec-approval` of `ai-test-flow-tests` |
| Azure DevOps key | Environment `azure-devops`, unchanged |
