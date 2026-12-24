# Technical debt

Known gaps that are accepted for now. Each entry says when to deal with it.

| ID | Gap | Risk | Plan |
|---|---|---|---|
| **TD-001** | Redaction finds sensitive field names and known secret values. It misses a secret with an unknown value in an unlabeled place, such as a token printed alone in a log line | A secret could reach public evidence | Before evidence comes from anything but short-lived synthetic runs, and no later than M1c, add a secret scanner such as gitleaks to the evidence step |
| **TD-002** | An interrupted run should be reported as `cancelled`. The code exists, but no test proves it | An interrupted run could get the wrong outcome | Add an automated test in M1b, with the nightly workflow: interrupt a run on Linux, then expect `cancelled` for the running test, `blocked` for the rest and a red run |
