# F-001: A transcript shows the support address, not the agent's sign-in address

| | |
|---|---|
| **Status** | closed |
| **Leading cause** | Product defect, confirmed |
| **Test case** | [TC-001](evidence/test-cases.md) of [SPEC-001: Conversation transcripts keep agent addresses private](evidence/spec.md) |
| **Fails on** | v4.20.0 |
| **Passes on** | v4.20.3 |
| **Application after the test** | healthy |
| **More** | [Bug text](bug.md), [Filed](receipts/file.json), [Closed](receipts/close.json), [Prevention](prevention.md) |

## What should be true

The acceptance criteria (AC) that this finding is about:

- [AC-1](evidence/spec.md?plain=1#L11): The transcript email does not contain the agent's sign-in address anywhere: headers, HTML or text.
- [AC-2](evidence/spec.md?plain=1#L12): Each agent reply in the transcript shows the inbox's support address as its sender.

## What the test reported

```text
Error: Expect the sender address of the agent reply to be "support@account-a.example.test"

expect(received).toBe(expected) // Object.is equality

Expected: "support@account-a.example.test"
Received: "agent.a.private@staff.example.test"
```

## Cause 1: Product defect, confirmed

In Chatwoot v4.20.0 the transcript email shows the agent's private sign-in address as the sender of the agent's reply, instead of the inbox's support address. This breaks [AC-2](evidence/spec.md?plain=1#L12) and also [AC-1](evidence/spec.md?plain=1#L11); the same test passes on v4.20.3, so the defect appears to be fixed there.

**Why it is confirmed:** The same test passed on v4.20.3, and failed on v4.20.0

**Proof**

[second/outcomes.json, line 17](evidence/second/outcomes.json#L17)

```text
"id": "TC-001",
      "title": "TC-001: A transcript shows the support address, not the agent's sign-in address",
      "outcome": "passed"
```

**Speaks for it**

[outcomes.json, line 23](evidence/outcomes.json#L23)

```text
Error: Expect the sender address of the agent reply to be
```

[spec.md, line 12](evidence/spec.md?plain=1#L12)

```text
Each agent reply in the transcript shows the inbox's support address as its sender.
```

[spec.md, line 11](evidence/spec.md?plain=1#L11)

```text
The transcript email does not contain the agent's sign-in address anywhere: headers, HTML or text.
```

[test-cases.md, line 14](evidence/test-cases.md?plain=1#L14)

```text
The agent's reply shows the support address as its sender
```

[second/run.json, line 9](evidence/second/run.json#L9)

```text
chatwoot/chatwoot:v4.20.3-ce
```

**Speaks against it**

[logs/chatwoot-v4-20-0-worker-1.log, line 198](evidence/logs/chatwoot-v4-20-0-worker-1.log#L198)

```text
Email sent from Agent A from Support A <support@account-a.example.test>
```

## Doubts from the review

- The raw transcript email is not in the evidence, so the address in its body is known only from the test's received value.
- The test code that reads the sender address from the email is not shown.
- The [AC-1](evidence/spec.md?plain=1#L11) check itself is not shown as failed; the [AC-1](evidence/spec.md?plain=1#L11) breach is inferred from the [AC-2](evidence/spec.md?plain=1#L12) failure.
- The fix in v4.20.3 is inferred from one passing run, with no changelog or code change shown.
- The quoted worker log line shows the support address as the email's own sender, so it does not directly support the claim.

## Lines the AI did not read

<details><summary>1273 lines</summary>

- logs/chatwoot-v4-20-0-mailpit-1.log: 4
- logs/chatwoot-v4-20-0-postgres-1.log: 69
- logs/chatwoot-v4-20-0-prepare-1.log: 12
- logs/chatwoot-v4-20-0-rails-1.log: 337
- logs/chatwoot-v4-20-0-redis-1.log: 8
- logs/chatwoot-v4-20-0-worker-1.log: 170
- second/logs/chatwoot-v4-20-3-mailpit-1.log: 4
- second/logs/chatwoot-v4-20-3-postgres-1.log: 69
- second/logs/chatwoot-v4-20-3-prepare-1.log: 12
- second/logs/chatwoot-v4-20-3-rails-1.log: 377
- second/logs/chatwoot-v4-20-3-redis-1.log: 8
- second/logs/chatwoot-v4-20-3-worker-1.log: 203

</details>

---

Causes proposed by AI (claude-opus-5-6, 2 calls, 17.7 s, $0.55). Code checked that each quote exists. Made from [finding.json](finding.json), which the checks use.
