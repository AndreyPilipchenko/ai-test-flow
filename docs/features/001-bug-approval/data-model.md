# Data model: Bug approval

## Finding: `findings/F-001/`

Existing fields are described in `findings/README.md`. New, required when a cause is a product defect:

| Item | Rule |
|---|---|
| `affectedVersion` | Same version as in `evidence/outcomes.json` |
| `fixedVersion` | Optional when filing, required when closing; must differ from `affectedVersion` |
| `bug.md` | First line `# <title>`, then plain text. Must say "probable" if no product defect is confirmed |

## Request

| Field | Rule |
|---|---|
| `finding` | `F-` and digits |
| `action` | `file` or `close` |
| `retestRun` | Digits; required when closing, refused when filing |

## Preview

Title and text exactly as they will be written, action, finding, test run, version, and a SHA-256 fingerprint over action, finding, bug number, title and text.

## Receipt: `findings/F-001/receipts/<action>.json`

| Field | Content |
|---|---|
| `finding`, `action`, `fingerprint` | From the request |
| `result` | `written`, `uncertain` or `not-written` |
| `reason` | Only when not `written` |
| `workItem` | Bug number, or null |
| `alreadyExisted` | True if an identical bug was found and nothing was created |
| `approvedBy`, `writeStartedAt` | Reviewer from GitHub; start of the write step |
| `approvalRun`, `testRun`, `commit` | Links to the approval and test runs, and the commit used |

## States

```text
open --file--> filed --close--> closed
```

`status` in `finding.json` changes in the pull request that adds the receipt, and `traceability.ts` checks that both agree.
