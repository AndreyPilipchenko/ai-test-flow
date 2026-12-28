# Contract: publish-bug command

```text
python3 scripts/publish_bug.py preview
python3 scripts/publish_bug.py write
```

| Input (environment) | Used by | Meaning |
|---|---|---|
| `FINDING`, `ACTION`, `RETEST_RUN` | both | The request |
| `GH_TOKEN` | both | Read access to this repository, and to the runs of the public repository `ai-test-flow-tests` |
| `GITHUB_*` | both | Set by GitHub: repository, owner, actors, event, branch, run, commit |
| `AZURE_DEVOPS_ORG`, `AZURE_DEVOPS_PROJECT`, `AZURE_DEVOPS_TOKEN` | write | Environment secrets |

| Command | Output | Exit code |
|---|---|---|
| `preview` | Text in the job summary, and `preview.json` in the format of [approval.md](../../004-slack-approvals/contracts/approval.md) | 0, or 1 with one plain reason |
| `write` | `receipt/<action>.json` once the approval bot's approval is found. The preview is built again, and its fingerprint must equal the approved one | 0 only if `written` |

The finding is read from `main`. If it is not there, it is a draft on the branch `bot/finding-f-001`. A draft is only read, never run, and is refused if

- its branch changes anything outside `findings/F-001/`,
- it contains a link, a program, another repository, a receipt or a file name with unusual characters,
- it is larger than 20 MB.

The owner starts a request by hand. The agent bot may start only `file` and `task`, with the event `publish-bug`, whose data names `finding` and `action`.

A test run counts only if it was started by hand on `main` of `ai-test-flow-tests` with its workflow `checks.yml`. Its evidence must contain:

| File | Rule |
|---|---|
| `run.json` | `githubRun` is this run, and `testsCommit` is the commit GitHub names for it |
| `outcomes.json` | Filing and tasks: equal to the copy in the finding. Closing: every case of the finding, also those in `alsoCases`, passed on the fixed version, and the application was healthy. Any other test that did not pass is named in the message and in the closing note |
| `cases.json` | Closing: the case is `automated`, not `outdated` |

Changes sent to Azure DevOps, at most one per approval:

| Action | Change |
|---|---|
| `file` | Create one Bug with title, repro steps and tag. The same content is first sent with `validateOnly` |
| `task` | Create one Task with title, description and tag, only for a finding whose leading cause is unknown |
| `close` | State `Done` plus one comment, only if exactly one bug has the tag of the finding and its revision is unchanged |
