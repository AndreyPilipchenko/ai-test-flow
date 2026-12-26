# F-002: A transcript from a professional inbox shows the business, not the agent

| | |
|---|---|
| **Status** | open |
| **Leading cause** | Product defect, confirmed |
| **Test case** | [TC-002](evidence/test-cases.md) of [SPEC-002: Transcripts hide the agent when the sender name is professional](evidence/spec.md) |
| **Fails on** | v4.20.0 |
| **Passes on** | v4.20.3 |
| **Application after the test** | healthy |
| **More** | [Bug text](bug.md), [Filed](receipts/file.json) |

## What should be true

The acceptance criteria (AC) that this finding is about:

- [AC-1](evidence/spec.md?plain=1#L11): The transcript email does not contain the agent's sign-in address anywhere: headers, HTML or text.
- [AC-2](evidence/spec.md?plain=1#L12): Each agent reply in the transcript shows the inbox's business name and support address as its sender.
- [AC-3](evidence/spec.md?plain=1#L13): The transcript email does not contain the agent's name anywhere: headers, HTML or text.
- [AC-4](evidence/spec.md?plain=1#L14): The transcript contains the customer's question and the agent's reply.

## What the test reported

```text
Error: Expect the name above the agent reply to be "Support B"

expect(received).toBe(expected) // Object.is equality

Expected: "Support B"
Received: "Agent B"
```

## Cause 1: Product defect, confirmed

In Chatwoot v4.20.0, the transcript of an inbox with the Professional sender name shows the agent's name (Agent B) above the agent reply instead of the business name (Support B). The email's From header is correct, so the fault appears to be in the transcript body; the same test passes on v4.20.3.

**Why it is confirmed:** The same test passed on v4.20.3, and failed on v4.20.0

**Proof**

[second/outcomes.json, line 27](evidence/second/outcomes.json#L27)

```text
"id": "TC-002",
      "title": "TC-002: A transcript from a professional inbox shows the business, not the agent",
      "outcome": "passed"
```

**Speaks for it**

[outcomes.json, line 45](evidence/outcomes.json#L45)

```text
Error: Expect the name above the agent reply to be
```

[spec.md, line 12](evidence/spec.md?plain=1#L12)

```text
Each agent reply in the transcript shows the inbox's business name and support address as its sender.
```

[test-cases.md, line 14](evidence/test-cases.md?plain=1#L14)

```text
and the support address as its sender
```

[run.json, line 9](evidence/run.json#L9)

```text
chatwoot/chatwoot:v4.20.0-ce
```

[second/run.json, line 9](evidence/second/run.json#L9)

```text
chatwoot/chatwoot:v4.20.3-ce
```

**Speaks against it**

[logs/chatwoot-v4-20-0-worker-1.log, line 238](evidence/logs/chatwoot-v4-20-0-worker-1.log#L238)

```text
Email sent from Support B <support@account-b.example.test>
```

## Doubts from the review

- The transcript email body is not in the evidence, so the wrong name is known only from the assertion message.
- The test source that extracts the name above the agent reply is not shown, so a parsing error cannot be fully excluded.
- The inbox's Professional setting is not shown directly; it is only inferred from the From header.
- The spec cites the inbox settings of v4.20.3, so it is not shown that v4.20.0 was already meant to hide the name in the transcript body.

## Lines the AI did not read

<details><summary>1858 lines</summary>

- outcomes.json: 22
- logs/chatwoot-v4-20-0-mailpit-1.log: 4
- logs/chatwoot-v4-20-0-postgres-1.log: 69
- logs/chatwoot-v4-20-0-prepare-1.log: 12
- logs/chatwoot-v4-20-0-rails-1.log: 508
- logs/chatwoot-v4-20-0-redis-1.log: 8
- logs/chatwoot-v4-20-0-worker-1.log: 199
- second/outcomes.json: 10
- second/logs/chatwoot-v4-20-3-mailpit-1.log: 4
- second/logs/chatwoot-v4-20-3-postgres-1.log: 69
- second/logs/chatwoot-v4-20-3-prepare-1.log: 12
- second/logs/chatwoot-v4-20-3-rails-1.log: 683
- second/logs/chatwoot-v4-20-3-redis-1.log: 8
- second/logs/chatwoot-v4-20-3-worker-1.log: 250

</details>

---

Causes proposed by AI (claude-opus-5-6, 2 calls, 18.5 s, $0.59). Code checked that each quote exists. Made from [finding.json](finding.json), which the checks use.
