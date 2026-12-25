# Quickstart: Bug approval

## Without GitHub or Azure DevOps

```sh
npm run test:scripts
```

Covers every refusal in the spec against a local stand-in server.

## For real, by the owner

**Once:** add the secrets `AZURE_DEVOPS_TOKEN` (work items only), `AZURE_DEVOPS_ORG` and `AZURE_DEVOPS_PROJECT` to the environment `azure-devops`.

1. In `ai-test-flow-tests`: Actions, **Checks**, Run workflow on `main` with the affected version. The run fails and keeps its evidence.
2. Merge a finding that uses this evidence.
3. In this repository: Actions, **Publish bug**, Run workflow with the finding and `file`. Read the summary, then approve.
   **Expected:** one bug, equal to the preview. The receipt is attached to the run.
4. Merge the receipt.
5. In `ai-test-flow-tests`, run **Checks** with the fixed version. It passes.
6. Run **Publish bug** with `close` and the number of that run. Read, then approve.
   **Expected:** the bug is `Done`, with a comment that names the run.

## Refusals to try

| Try | Expected |
|---|---|
| Reject the approval | Nothing is written |
| Ask to file the same finding again | Stops and shows the bug number |
| Close with the failing run | Stops before the preview |
| Name a run from another branch, or from this repository | Stops before the preview |
| Close with a run in which the case was outdated | Stops before the preview |
| Approve as the agent bot | GitHub refuses |
