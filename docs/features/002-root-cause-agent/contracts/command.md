# Contract: starting the agent

```text
python agents/root_cause/start.py --case TC-001 --finding F-001 --run <folder> [--second <folder>] [--plain]
```

| Option | Meaning |
|---|---|
| `--case` | The test case to explain |
| `--finding` | New folder in `findings/`. The agent stops if it exists |
| `--run`, `--second` | Evidence folders, downloaded by the owner |
| `--plain` | One request without rounds or review, for the comparison. Writes no draft |

## Order
1. Refuse wrong input: case passed or absent, finding exists, evidence incomplete
2. `check-evidence.ts`: stop if a known secret is found, or if masking the evidence again would change a line. It prints the file name, never the text
3. Read the spec and case at the tested commit
4. Start the container with the evidence read-only and one empty output folder
5. Run `check-finding.ts` on the draft. Only a draft that passes is copied to `findings/`
6. Print the result, the cost, what to review, and a reminder: a possible new vulnerability is reviewed privately and never committed

Nothing is staged, committed or sent.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Draft written, including "unknown" |
| 1 | Cancelled, or the draft did not pass the finding check |
| 2 | Refused before any use of the model |

## Several failed tests

Runs in the same container. `watch.py` starts it, see [agents/README.md](../../../../agents/README.md).

```text
python -m root_cause.group --cases TC-001 TC-002 --finding F-003
```

| Input or output | Content |
|---|---|
| `--finding` | First free number. Each further finding gets the next one |
| `specs/<case>/` in the evidence | `spec.md` and `test-cases.md` of each case |
| `known.json` in the evidence | Optional: `{ finding, case, version, route, summary, errors }` for each finding |
| `<finding>/` in the output | Record and draft of one full analysis |
| `result.json` in the output | For each test: `analysed`, `same cause` with its quote, or `not analysed` with the reason |

One run costs at most 6 dollars, and each step in it at most 2. Any limit or failed call stops the whole run: finished drafts stay, and the exit code is 1.

## The container
- No `.env`, GitHub or Azure DevOps access, repository, or Docker socket
- Only way out: a proxy that allows the model's sites
- Not root, no Linux capabilities
- Keeps the existing Claude sign-in
