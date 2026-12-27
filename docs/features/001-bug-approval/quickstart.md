# Quickstart: Bug approval

## Without GitHub or Azure DevOps

```sh
npm run test:scripts
```

Covers every refusal in the spec against a local stand-in server.

## For real, by the owner

The approvals come from Slack, so the bot must be running: [set it up](../004-slack-approvals/quickstart.md), then [start it](../../../approvals/README.md).

**Once:** add the secrets `AZURE_DEVOPS_TOKEN` (work items only), `AZURE_DEVOPS_ORG` and `AZURE_DEVOPS_PROJECT` to the environment `azure-devops`.

1. In `ai-test-flow-tests`: Actions, **Checks**, Run workflow on `main` with the affected version. The run fails and keeps its evidence.
2. Have a finding that uses this evidence: a draft on its branch `bot/finding-f-xxx`, for example after Continue in Slack, or a finding on `main`.
3. In this repository: Actions, **Publish bug**, Run workflow with the finding and `file`. After Continue, this starts by itself. Read the message in Slack, press Approve and confirm.
   **Expected:** one bug, equal to the preview. The receipt is attached to the run.
4. Nothing to merge yet. The receipt stays with the run until [the finding is collected](../../../findings/README.md).
5. In `ai-test-flow-tests`, run **Checks** with the fixed version. It passes.
6. Run **Publish bug** with `close` and the number of that run. Read the message in Slack, press Approve and confirm.
   **Expected:** the bug is `Done`, with a comment that names the run.

## Refusals to try

| Try | Expected |
|---|---|
| Press Reject in Slack | Nothing is written |
| Ask to file the same finding again | No second bug. It stops and shows the bug number, or the new receipt names the bug that exists already |
| Close with the failing run | Stops before the preview |
| Name a run from another branch, or from this repository | Stops before the preview |
| Close with a run in which the case was outdated | Stops before the preview |
| Approve as the agent bot | GitHub refuses |
