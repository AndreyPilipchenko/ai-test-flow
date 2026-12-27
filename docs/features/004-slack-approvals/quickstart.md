# Quickstart: set up the trial, then prove that it works

The owner does part 1 and enters every key. Nothing here has been tried yet: the steps come from the documentation of GitHub and Slack, read on 2026-12-26. Results go into `research.md`.

## Part 1: Set up

### 1. Slack app

1. Use a workspace where your account has two-factor sign-in.
2. Open <https://api.slack.com/apps>, choose **Create New App**, then **From a manifest**, and paste:

   ```yaml
   _metadata:
     major_version: 1
   display_information:
     name: ai-test-flow approvals
   features:
     bot_user:
       display_name: ai-test-flow approvals
       always_online: false
     slash_commands:
       - command: /stats
         description: How the root cause agent worked
         usage_hint: "[F-003]"
         should_escape: true
   oauth_config:
     scopes:
       bot:
         - chat:write
         - commands
   settings:
     interactivity:
       is_enabled: true
     org_deploy_enabled: false
     socket_mode_enabled: true
     token_rotation_enabled: false
   ```

   The bot can write messages and receive its buttons and command. It cannot read any channel. With Socket Mode it needs no public address.
3. **Basic Information → App-Level Tokens**: create a token with only the scope `connections:write`. This is `SLACK_APP_TOKEN`
4. **Install App**: install it. The bot token is `SLACK_BOT_TOKEN`.
5. Create a private channel with only yourself, and type `/invite @ai-test-flow approvals` in it.
6. Copy two IDs: the channel ID from the channel's details, and your member ID from your profile. Names do not work, because they can be changed.

### 2. GitHub App "approval bot"

**Settings → Developer settings → GitHub Apps → New GitHub App**

| Field | Value |
|---|---|
| Name | For example `ai-test-flow-approvals` |
| Homepage URL | Address of the main repository |
| Webhook | **Active**, with the address `https://example.invalid/unused` |
| Repository permissions | **Actions: Read-only**, **Deployments: Read and write**. Nothing else |
| Subscribe to events | **Deployment protection rule** |
| Where can it be installed | Only on this account |

The webhook is needed only because GitHub offers the event only with an active webhook. The bot asks GitHub instead of waiting for calls, and the address can never exist. If GitHub does not accept the address, stop and report it: that is a result of the trial.

Create a private key, and install the app on `ai-test-flow` and `ai-test-flow-tests` only.

### 3. GitHub App "spec merger"

The same page, with **Webhook** not active and only **Contents: Read and write**. Merging needs no other right. Create a key, and install the app on `ai-test-flow-tests` only.

### 4. Agent bot (exists)

Add **Actions: Read-only** to its permissions, and accept the change in its installation. It must not get **Deployments**: with it, an agent could answer a waiting step.

### 5. Trial environment

In `ai-test-flow-tests`, **Settings → Environments → New environment**, name `trial`:

- Deployment protection rules: only the approval bot, no required reviewers
- **Allow administrators to bypass** switched off
- Deployment branches: only `main`
- Environment secrets `SPEC_MERGER_APP_ID` and `SPEC_MERGER_PRIVATE_KEY`

### 6. Review rule

**Settings → Rules → Rulesets** in `ai-test-flow-tests`. Add the spec merger to the bypass list of **two** rulesets, `main` and `main: only the owner merges`, and choose **For pull requests only** in both. Leave `main: checks must pass` as it is, so that the merger cannot skip the checks.

### 7. Keys in `.env`

```text
SLACK_APP_TOKEN=
SLACK_BOT_TOKEN=
SLACK_OWNER_ID=
SLACK_CHANNEL_ID=
APPROVAL_APP_ID=
APPROVAL_APP_PRIVATE_KEY=""
```

The key of the spec merger does not belong here. Delete the downloaded key files afterwards.

### 8. Switch Publish bug to the approval bot

Only after the pull request with the new Publish bug is merged. Until this is done, Publish bug refuses every request.

In `ai-test-flow`, **Settings → Environments → azure-devops**:

- Switch **Required reviewers** off
- Under the deployment protection rules, enable the approval bot
- Leave **Allow administrators to bypass** off, and only `main` as deployment branch

Then start the bot ([approvals/README.md](../../../approvals/README.md)), and rebuild the agent container, which has its own copy of `open-pr`. To go back to GitHub's own button, revert the pull request as well: the new workflow accepts no other approver.

### 9. Environment for spec approvals

Only after `approve-spec.yml` is on `main` of `ai-test-flow-tests`. In that repository, **Settings → Environments → New environment**, name `spec-approval`:

- Deployment protection rules: only the approval bot, no required reviewers and no wait timer
- **Allow administrators to bypass** switched off
- Deployment branches: **Selected branches and tags**, with only the branch `main`
- Environment secrets `SPEC_MERGER_CLIENT_ID` (the Client ID on the app's page, not the App ID) and `SPEC_MERGER_PRIVATE_KEY`

If the key file was deleted, create a new key on the page of the spec merger and delete the old key there. The review rule of step 6 stays as it is.

To ask for an approval: **Actions → Approve spec → Run workflow** on `main`, with the number of the pull request. The bot must be running.

### 10. Environment for reruns

Before `rerun.yml` is merged in `ai-test-flow-tests`. In that repository, **Settings → Environments → New environment**, name `rerun`:

- Deployment protection rules: only the approval bot, no required reviewers and no wait timer
- **Allow administrators to bypass** switched off
- Deployment branches: **Selected branches and tags**, with only the branch `main`
- No secrets

If GitHub meets an environment that does not exist, it creates one without rules. The run would not wait then, but its check would stop it before any test.

## Part 2: The trial

A temporary workflow in `ai-test-flow-tests` can be started by hand, by the agent bot, and after a failed run. It waits at `trial` and then prints who approved and with which comment.

| # | Do | Expect |
|---|---|---|
| **1** | Start it by hand, answer with the approval bot's key | It continues |
| **2** | Read the approvals of that run in the same run | The app's name, the decision and the complete comment |
| **3** | Merge a trial pull request with the spec merger, then push to `main` directly | Merged; refused |
| **4** | Let one run of Checks fail, then look at both runs | Checks is finished and failed; the trial waits and continues after the answer |
| **5** | Start it with the agent bot through `repository_dispatch`, then try to answer it with the same key | It runs from `main` and waits; the answer is refused |
| **6** | Send a message with a button, press it as the owner and as a second user | Both presses arrive with the right user ID, and no port is open |

Then remove the workflow, the environment and, if row 3 failed, the bypass in both rulesets.

## Part 3: Prove the finished parts

| # | Do | Expect |
|---|---|---|
| **1** | Request a bug, reject it, request it again, approve | Nothing written; then one bug with exactly the shown text |
| **2** | Press as another user, press twice, press an old message, change the draft after the message | Nothing changes |
| **3** | Try to change a file, merge and start a workflow with the approval bot's key | Refused each time |
| **4** | Approve a spec change; then try one with a test, a deleted file, a failed check, a new commit after the message | Merged; each of the others is not |
| **5** | Collect two finished findings and one without a bug or task | One pull request; the third is listed as not yet approved |
| **6** | One message of each kind in [local-messages.md](./contracts/local-messages.md) | Only the buttons of its kind, and each does only what it says |
| **7** | Press Keep private, then look at GitHub | No new branch |
| **8** | Press Continue for a finding with an unknown cause, then Approve; request the same task again | One task; the second request is refused |
| **9** | Leave a failed run alone; press Rerun for another one | Nothing runs; the same version and commit run once |
| **10** | Try to close a bug with a passed rerun, and with a retest in which one test of the finding failed | Refused, with the reason |
| **11** | `/stats`, `/stats F-003`, an unknown finding, and as another user | Numbers of the record; a clear answer; nothing for the other user |
