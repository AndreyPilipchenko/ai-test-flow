# SPEC-002: Transcripts hide the agent when the sender name is professional

**Risk:** privacy. A team chooses the professional sender name so that customers see the business, not the person who replied.

## Requirement

When an email inbox uses the "Professional" sender name, a conversation transcript shows the business as the sender of agent replies. The recipient learns neither the agent's name nor their sign-in address.

## Acceptance criteria

- **AC-1:** The transcript email does not contain the agent's sign-in address anywhere: headers, HTML or text.
- **AC-2:** Each agent reply in the transcript shows the inbox's business name and support address as its sender.
- **AC-3:** The transcript email does not contain the agent's name anywhere: headers, HTML or text.
- **AC-4:** The transcript contains the customer's question and the agent's reply.

AC-4 makes sure that an empty or broken transcript cannot pass AC-1 and AC-3.

## Limits

- Email inboxes with the "Professional" sender name only. SPEC-001 covers the default, "Friendly".
- The inbox has no business name of its own, so Chatwoot uses the inbox name. A separately configured business name is not covered.
- An agent who writes their own name in a reply is not covered.
- Chatwoot Community Edition. Synthetic data only.

## Sources

| Source | Used for |
|---|---|
| [Pull request #16791](https://github.com/chatwoot/chatwoot/pull/16791) | With "Professional", a reply shows the business name and the support address. The agent's name is not shown (AC-2, AC-3) |
| [Issue #10824](https://github.com/chatwoot/chatwoot/issues/10824) | The agent's address should not be shown in the transcript (AC-1) |
| Chatwoot's inbox settings, v4.20.3 | "Use only the configured business name as the sender name in the email header" (AC-3) |
| Our own addition | Transcript content (AC-4), and that the name appears nowhere in the email, not only in the sender (AC-3) |

## Open questions

None.
