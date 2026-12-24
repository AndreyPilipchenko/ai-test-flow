# 0001: Results of the M0 trials

- **Date:** 2026-12-24
- **Status:** accepted

M0 tried the risky parts of the plan before building on them. Each trial had a time limit and a fallback.

## Decisions

| Trial | Result | Decision |
|---|---|---|
| Chatwoot in Docker | Passed | Start it fresh for every run, locally and in GitHub Actions |
| Bug candidate | Passed | Use [#10824](https://github.com/chatwoot/chatwoot/issues/10824) for the first full loop |
| Isolated agent | Passed, with open checks | Agents work in the container under the bot identity |
| Bounded browser agent | Passed with our own guard | Allow live AI browsing, only through the guard |
| Azure DevOps | Passed | File and close bugs there, each one approved by a person |
| Test harness | Passed, with conditions | Use [iTestFlow-Harness](https://github.com/iTestFlow/iTestFlow-Harness) v5.1.0 for test automation in M1a, under the conditions below |

## Measurements

### Chatwoot
One run per row, from an empty database. Memory is a single reading just after seeding, not a peak.

| Where | Version | Image download | Start until healthy | Seed | Memory |
|---|---|---|---|---|---|
| GitHub runner, 2 CPUs, 7.7 GB | v4.20.0 | 38.8 s | 42.8 s | 19.4 s | 1.0 GB |
| GitHub runner, 2 CPUs, 7.7 GB | v4.20.3 | 38.8 s | 38.7 s | 17.4 s | 1.0 GB |
| Local, 24 CPUs, 31 GB | v4.20.0 | 96.6 s | 29.1 s | 12.1 s | 1.0 GB |
| Local, 24 CPUs, 31 GB | v4.20.3 | 76.0 s | 24.0 s | 10.6 s | 1.0 GB |

A whole runner job took just under 2 minutes, which leaves room in the 10-minute target for pull request checks.

### Bug #10824
An agent replies in an email inbox, then sends the conversation transcript. The same script ran twice locally and once on a GitHub runner for each version.

| Version | Sender shown for the agent's reply |
|---|---|
| v4.20.0 | The agent's private sign-in address |
| v4.20.3 | The shared support address |

Only the default "friendly" sender name was tested.

### Isolated agent
- All 28 checks pass inside the container. In an ordinary container, 14 of the first 26 failed, so the checks can fail.
- The bot's token covers one repository. It opened a pull request, and GitHub refused its attempt to approve it.

### Browser agent
- Playwright's own allowed-sites list blocked direct visits but not a redirect. `agent/browser-guard.mjs` checks the site after every action and closes the page.
- The guard passed 13 of 13 checks without AI. With AI, it refused a redirect and a fourth action on a three-step limit.

### Azure DevOps
One approved test bug was created, moved to `Done` and read back.

### Harness
One small case, "an agent sees only conversations of their own account", went from a Markdown source to a reviewed Playwright test on v4.20.3.

| Measure | Result |
|---|---|
| Time | 23 minutes, plus 2 minutes for a first run that was blocked |
| Reported usage at API prices | $6.60, plus $2.15 for the blocked run |
| Independent review | First version rejected for two weak checks; approved after one repair |
| Passing runs | 2 by the harness, then 5 outside it: 2 direct and 3 through a proxy with unchanged data |

The test, unchanged, was then given wrong data. Each run signed in successfully and failed at the matching check:

| Wrong data | Check that failed |
|---|---|
| Customer B added to agent A's list | Customer B is not listed |
| Customer A renamed in the list | Customer A is listed |
| Customer A's message changed | The message is visible |

Earlier wrong-data runs were discarded, because Chatwoot had refused the sign-in and the checks never ran.

**Conditions for using it**
- Its browser ignores proxies, so the container has a forwarder for Chatwoot's web port only.
- It reported that its default Allure reports hold the sign-in email and password in plain text. No such report is published until that is fixed and checked.
- Its own browser uses an alpha build of Playwright. Version and browser builds stay pinned.
- Each generated test must be shown to fail on wrong data before it is accepted.
- Time and usage are recorded for each case. If they stay this high for small cases, switch to the fallback: a few focused skills of our own.

## Known limits

- **Owner bypass:** the owner can merge their own pull request without a review, because GitHub does not let authors approve their own. The bot has no bypass.
- **Allowed sites:** the proxy filters by site, not content. An agent could still send data to an allowed site such as GitHub.
- **Redirects:** the guard hides the other site's content, but the request is still sent. Only the proxy stops requests to the internet.
- **Azure DevOps token:** it is wider than work items only. The owner accepted this while it stays in the ignored `.env`.
- **Sign-in limits:** Chatwoot allows 5 sign-ins per address in 5 minutes, 10 per user in 15 minutes and 25 open sessions per user. Tests must reuse signed-in sessions.
- **One harness case:** a single small case does not show how the harness copes with larger ones.
- **M0 itself:** the main AI session ran directly on the owner's computer, outside the container.

## Branch rules on `main`

Turned on after the repository became public. They require a pull request and one approval, ask for a code owner review, cancel approvals when new commits arrive, and block deletion and force pushes.

| Tried as the bot | Result |
|---|---|
| Push to `main` | Refused |
| Merge its own pull request without a review | Refused |
| Change the rules | Refused |
| Push to its own branch | Allowed, as intended |

### A person must do every merge

With only the rules above, the bot approved a pull request opened by the owner and then merged it ([#4](https://github.com/AndreyPilipchenko/ai-test-flow/pull/4)). The code owner review did not prevent this. The probable reason is that the owner was both the author and the only code owner. The merged change was a wanted one.

A second rule now restricts updates of `main` to the owner, and only through a pull request. The bot can still push its own branches and open pull requests.

The trade-off is that the owner's merges bypass the rules, so the owner must check the review and the test results before merging.
