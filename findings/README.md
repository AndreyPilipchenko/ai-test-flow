# Findings

Redacted root cause analysis records, one folder per finding:

| File | Content |
|---|---|
| `F-001/finding.md` | **Start here.** The readable page: causes, quotes with links to their lines, doubts |
| `F-001/finding.json` | The same data for the checks |
| `F-001/bug.md` | For a product defect: `# <title>`, then the exact bug text as plain text |
| `F-001/evidence/` | Redacted evidence from the test run |
| `F-001/receipts/` | Record of each approved bug write |
| `F-001/prevention.md` | What catches the bug from now on, and what could still get through |

`node scripts/check-finding.ts` rejects quotes that are not in the evidence, and a "confirmed" cause without a proving check. It also rejects a product defect without proof when the test did not fail an assertion or the app was not healthy. A person still judges the reasoning.

`finding.md` is made from `finding.json`. After a change there, run `python agents/root_cause/readable.py findings/F-001`; a check fails if the page is out of date.
 Possible Chatwoot vulnerabilities are reported privately and are not recorded here until resolved.

For a product defect, `finding.json` also names `affectedVersion` and, once known, `fixedVersion`. The owner files and closes bugs with the **Publish bug** workflow; see its [quickstart](../docs/features/001-bug-approval/quickstart.md).
