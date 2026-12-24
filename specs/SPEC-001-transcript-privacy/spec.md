# SPEC-001: Conversation transcripts keep agent addresses private

**Risk:** privacy. An agent's sign-in address is personal data and part of their login.

## Requirement

When an agent emails a conversation transcript from an email inbox, the recipient sees who replied, but never the agent's own sign-in address.

## Acceptance criteria

- **AC-1:** The transcript email does not contain the agent's sign-in address anywhere: headers, HTML or text.
- **AC-2:** Each agent reply in the transcript shows the inbox's support address as its sender.
- **AC-3:** The transcript contains the customer's question and the agent's reply.

AC-3 makes sure that an empty or broken transcript cannot pass AC-1.

## Limits

- Email inboxes with the default "friendly" sender name only. The "professional" setting is not covered.
- Chatwoot Community Edition, tested on v4.20.0 and v4.20.3.
- Synthetic data only.

## Sources

| Source | Used for |
|---|---|
| [Issue #10824](https://github.com/chatwoot/chatwoot/issues/10824) | The agent's address should not be shown in the transcript (AC-1) |
| [Pull request #16791](https://github.com/chatwoot/chatwoot/pull/16791) | Agent replies show the sender the customer saw (AC-2) |
| Our own addition | Transcript content (AC-3) |

## Open questions

None.
