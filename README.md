# ai-test-flow

A portfolio project showing how a B2B SaaS team could use AI in quality work while people keep the decisions that matter.

> **Status: early work.** The M0 trials are done; see the [results](docs/decisions/0001-m0-trials.md). M1a, one bug through the full loop, is in progress: the first test, the checks and the bug approval exist, the first finding does not yet.

## Goal

```text
spec → cases → tests → finding → root cause → bug or test repair → verified → closed → prevention
```

Every step should be traceable, and a person decides three things: the spec, the merge, and any action in an outside system.

The company in the scenario is fictional. The application under test is real: [Chatwoot](https://github.com/chatwoot/chatwoot) Community Edition.

## Planned tools

| Area | Tool |
|---|---|
| UI and API tests | Playwright, TypeScript |
| CI/CD | GitHub Actions |
| Bugs and run status | Azure DevOps |
| Performance | k6, sitespeed.io |
| Stability | Chaos Toolkit |

## Milestones

| Milestone | Result |
|---|---|
| **M0** | Trials of the risky parts |
| **M1** | One bug through the full loop, then account isolation, then a service boundary and production checks |
| **M2** | Measured root cause analysis and guarded test repair |
| **M3** | Performance checks |
| **M4** | Stability checks |

## Structure

| Folder | Purpose |
|---|---|
| `agent/` | Isolated container for AI agents |
| `aut/chatwoot/` | Setup of the application under test |
| `src/core/` | Code that works for any application |
| `src/chatwoot/` | Chatwoot page objects and API services |
| `ai-test-flow-tests/` | Your clone of the [test repository](https://github.com/AndreyPilipchenko/ai-test-flow-tests) with the approved requirements, test cases and tests; ignored by Git |
| `policy/` | Risk tiers and agent limits |
| `findings/` | Root cause analysis records |
| `scripts/` | Repository checks |
| `docs/decisions/` | Decision records |
| `docs/technical-debt.md` | Known gaps and planned tests |

## Development

Requires Node.js 24, and Python 3.12 or newer for one check.

```sh
git clone https://github.com/AndreyPilipchenko/ai-test-flow-tests.git
npm ci
npm ci --ignore-scripts --prefix ai-test-flow-tests
npm run test:scripts         # tests of our own checks
python -m unittest discover -s scripts
npm run typecheck
npm run check:local-files    # no local-only file is tracked
npm run check:traceability   # criterion, case, test, finding and bug are linked
```

## Licence

[MIT](LICENSE). See [NOTICE.md](NOTICE.md) for credits.
