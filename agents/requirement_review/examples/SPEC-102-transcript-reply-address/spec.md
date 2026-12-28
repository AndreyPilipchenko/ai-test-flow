# SPEC-102: The recipient of a transcript can answer the agent

**Risk:** support quality. A customer who has a question about a transcript should reach the right person.

## Requirement

When an agent emails a conversation transcript from an email inbox with the "Friendly" sender name, the recipient sees who replied and how to reach this person.

## Acceptance criteria

- **AC-1:** Each agent reply in the transcript shows the agent's own sign-in address as its sender.
- **AC-2:** The transcript contains the customer's question and the agent's reply, in the order in which they were sent.
- **AC-3:** The transcript is not sent to an unsuitable recipient.

## Limits

- Email inboxes with the "Friendly" sender name only.
- Chatwoot Community Edition, tested on v4.20.3.
- Synthetic data only.

## Sources

| Source | Used for |
|---|---|
| Our own addition | All criteria |

## Open questions

None.
