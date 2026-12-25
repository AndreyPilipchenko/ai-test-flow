# Quickstart: prove that it works

**Needs:** Docker, Node 24, `.env` from `aut/chatwoot/init-env.ts`.

```text
git submodule update --init
npm ci --ignore-scripts
npm ci --ignore-scripts --prefix ai-test-flow-tests
```

| # | Do | Expect |
|---|---|---|
| **1** | `node aut/chatwoot/start.ts v4.20.3`, then `npm test`, twice | TC-001 passed, both times |
| **2** | The same with `v4.20.0` | TC-001 failed: the transcript shows the private address |
| **3** | v4.20.3 with altered emails: address in a header, encoded address, missing question, other sender, no email | Each fails at its own check |
| **4** | Compare the moved test with the generated one | No check or expected value removed |
| **5** | `npm run test:scripts` | Planted secrets are found in unmasked data and not in the report; a forced masking error leaves nothing |
| **6** | Open the report with the network off, then on | It works; no request leaves the page |
| **7** | Merge three small changes in the test repository, two of them quickly | One open link pull request, newest commit, within five minutes |
| **8** | In a test repository pull request, try to use the `link-update` environment | GitHub refuses |
| **9** | Remove a test, use an unknown case number, omit the number, drop a result, break the link | Each is rejected |

Rows 1 to 3 are run on the moved test. Results from before the move do not count.
