# Contract: publish-bug command

```text
node scripts/publish-bug.ts preview
node scripts/publish-bug.ts write
```

| Input (environment) | Used by | Meaning |
|---|---|---|
| `FINDING`, `ACTION`, `RETEST_RUN` | both | The request |
| `GH_TOKEN` | both | Read access to the repository and its runs |
| `GITHUB_*` | both | Set by GitHub: repository, owner, actors, branch, run, commit |
| `FINGERPRINT` | write | From the preview |
| `AZURE_DEVOPS_ORG`, `AZURE_DEVOPS_PROJECT`, `AZURE_DEVOPS_TOKEN` | write | Environment secrets |

| Command | Output | Exit code |
|---|---|---|
| `preview` | Text in the job summary, `fingerprint` as step output | 0, or 1 with one plain reason |
| `write` | `receipt/<action>.json` once the approval is verified | 0 only if `written` |

Changes sent to Azure DevOps, at most one per approval:

| Action | Change |
|---|---|
| `file` | Create one Bug with title, repro steps and tag. The same content is first sent with `validateOnly` |
| `close` | State `Done` plus one comment, only if the revision is unchanged |
