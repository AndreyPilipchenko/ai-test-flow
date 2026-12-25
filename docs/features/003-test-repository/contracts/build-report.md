# Command: build-report

```text
node --env-file=.env scripts/build-report.ts <raw results> <outcomes.json> <report folder>
```

**Result:** `<report folder>/index.html`, one file that works without a network.

| Situation | Exit | Left behind |
|---|---|---|
| Report built, searched and equal to the outcomes | 0 | The report |
| No raw results | 1 | Nothing |
| A file is not text, or not valid after masking | 1 | Nothing |
| A known secret is still in the masked data or in the finished report, also encoded | 1 | Nothing |
| Allure's analytics block is not found exactly once | 1 | Nothing |
| A test or its result differs from `outcomes.json` | 1 | Nothing |

- The raw results are deleted in every case.
- Messages name the file and the reason, never the secret.
- The exit code never changes a test's outcome. Playwright has decided before.
