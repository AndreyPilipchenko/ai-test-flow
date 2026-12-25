# Workflow: update-link

**Runs in** `ai-test-flow-tests`, on a push to `main` or when the owner starts it on `main`.

**Needs:** environment `link-update`, limited to `main`, with the variable `BOT_APP_ID` and the secret `BOT_PRIVATE_KEY`, entered by the owner.

**Access while running:** one short-lived token for `ai-test-flow` only, with `contents: write` and `pull_requests: write`.

| Situation | Result |
|---|---|
| The link already points to the newest commit | Nothing changes |
| No link pull request is open | One is opened |
| One is open | It moves to the newest commit |
| Two merges shortly after each other | Runs wait for each other; the last one wins |
| Access refused, or an API error | Red run, link unchanged. The owner can start it again |

The job downloads no code. Its pull request is made by the bot, so the checks here start by themselves.
