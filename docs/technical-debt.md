# Technical debt

Known gaps that are accepted for now. Each entry says when to deal with it.

| ID | Gap | Risk | Plan |
|---|---|---|---|
| **TD-001** | Redaction finds sensitive field names and known secret values. It misses a secret with an unknown value in an unlabeled place, such as a token printed alone in a log line | A secret could reach public evidence | Before evidence comes from anything but short-lived synthetic runs, and no later than M1c, add a secret scanner such as gitleaks to the evidence step |
| **TD-002** | An interrupted run should be reported as `cancelled`. The code exists, but no test proves it | An interrupted run could get the wrong outcome | Add an automated test in M1b, with the nightly workflow: interrupt a run on Linux, then expect `cancelled` for the running test, `blocked` for the rest and a red run |
| **TD-003** | Each test signs in through the login page. Chatwoot allows 5 sign-ins in 5 minutes from one address, and 10 in 15 minutes for one user | With several tests, a sign-in is refused and looks like a broken test | With the second test of the same user: sign in once per user in the setup project and share the session. TC-001 and TC-002 use different users, so sharing would not save a sign-in in one run. Until then, leave 5 minutes after two local runs. The session file holds a token, so keep it out of Git, the evidence and the report. Fewer parallel tests alone do not help, because the limit counts over time |
| **TD-004** | No provider besides Claude Code was tried with its real service. The connection through LangChain was tested only against a stand-in for OpenAI | The first real run could fail, or cost something else than calculated | In M7, or earlier with the first real use: a key with a monthly cap, one example case, and a comparison of the calculated cost with the provider's own numbers |
