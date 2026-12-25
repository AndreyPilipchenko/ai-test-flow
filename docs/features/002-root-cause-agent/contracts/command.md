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

## The container
- No `.env`, GitHub or Azure DevOps access, repository, or Docker socket
- Only way out: a proxy that allows the model's sites
- Not root, no Linux capabilities
- Keeps the existing Claude sign-in
