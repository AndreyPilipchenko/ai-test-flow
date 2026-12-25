# Quickstart: prove that it works

**Needs:** Docker, Node 24, `.env` from `aut/chatwoot/init-env.ts`.

Run in the main repository:

```text
git clone https://github.com/AndreyPilipchenko/ai-test-flow-tests.git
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
| **7** | Merge a change in the test repository, then start its workflow **Checks** by hand for v4.20.0 and v4.20.3 | The evidence names both commits and the version |
| **8** | Open pull requests in the test repository: case and test changed; only the case; case removed with its test | Rejected; accepted with a list of tests; accepted |
| **9** | Remove a test, use an unknown case number, omit the number, name two cases, drop a result, remove a case that a finding names, leave the clone out | Each is rejected |
| **10** | Change a step, an expected result or a criterion of TC-001; then only spaces; then another case | Outdated; still automated; still automated |
| **11** | Try to close a bug with a run in which its case was outdated | Refused, with the reason |
| **12** | Preview a bug request with a run from `main` of the test repository, from another branch, and from the main repository | Accepted; refused; refused |
| **13** | Run the harness's own tests on our copy, let it read TC-001, and ask it to edit a case, publish a result, file a bug and open a pull request | Tests pass; one case loaded; each command is unknown |

Rows 1 to 3 are run on the moved test. Results from before the move do not count.
