# F-003: A transcript from a professional inbox shows the business, not the agent

| | |
|---|---|
| **Status** | open |
| **Leading cause** | Product defect, probable |
| **Test case** | [TC-002](evidence/test-cases.md) of [SPEC-002: Transcripts hide the agent when the sender name is professional](evidence/spec.md) |
| **Fails on** | v4.20.0 |
| **Application after the test** | healthy |
| **More** | [Bug text](bug.md) |

## What should be true

The acceptance criteria (AC) that this finding is about:

- [AC-2](evidence/spec.md?plain=1#L12): Each agent reply in the transcript shows the inbox's business name and support address as its sender.
- [AC-3](evidence/spec.md?plain=1#L13): The transcript email does not contain the agent's name anywhere: headers, HTML or text.

## What the test reported

```text
Error: Expect the name above the agent reply to be "Support B"

expect(received).toBe(expected) // Object.is equality

Expected: "Support B"
Received: "Agent B"
```

## Cause 1: Product defect, probable

In Chatwoot v4.20.0 the transcript email from the professional inbox Support B shows the agent name Agent B above the agent reply instead of the business name, which violates [AC-2](evidence/spec.md?plain=1#L12) and [AC-3](evidence/spec.md?plain=1#L13). The mail log already names only Support B as the sender of the email, so the fault appears to be in the transcript body, not in the inbox setup.

**Why it is only probable:** There is no second run

**What would prove or disprove it:** Open the TC-002 transcript email in Mailpit and read the sender line above the agent reply in the HTML and text parts, and confirm that inbox 2 has the sender name type Professional. If the line shows Agent B with that setting, the defect is confirmed.

**Speaks for it**

[outcomes.json, line 45](evidence/outcomes.json#L45)

```text
Error: Expect the name above the agent reply to be
```

[spec.md, line 12](evidence/spec.md?plain=1#L12)

```text
Each agent reply in the transcript shows the inbox
```

[spec.md, line 13](evidence/spec.md?plain=1#L13)

```text
name anywhere: headers, HTML or text.
```

[logs/chatwoot-v4-20-0-worker-1.log, line 238](evidence/logs/chatwoot-v4-20-0-worker-1.log#L238)

```text
Email sent from Support B
```

**Speaks against it**

[spec.md, line 31](evidence/spec.md?plain=1#L31)

```text
Use only the configured business name as the sender name in the email header
```

## Doubts from the review

- The body of the transcript email is not in the evidence, so the name above the reply is known only from the test's error.
- The code that reads the name above the reply is not shown, so a wrong selector or parser cannot be fully excluded.
- No line shows the sender name setting of the inbox directly; it is only inferred from the sender in the mail log.
- The spec cites inbox settings from v4.20.3 while the run used v4.20.0, so the expected behaviour may have come in a later version.

## Lines the AI did not read

<details><summary>825 lines</summary>

- outcomes.json: 22
- logs/chatwoot-v4-20-0-mailpit-1.log: 4
- logs/chatwoot-v4-20-0-postgres-1.log: 69
- logs/chatwoot-v4-20-0-prepare-1.log: 12
- logs/chatwoot-v4-20-0-rails-1.log: 509
- logs/chatwoot-v4-20-0-redis-1.log: 8
- logs/chatwoot-v4-20-0-worker-1.log: 201

</details>

---

Causes proposed by AI (claude-opus-5-6, 2 calls, 23.5 s, $0.61). Code checked that each quote exists. Made from [finding.json](finding.json), which the checks use.
