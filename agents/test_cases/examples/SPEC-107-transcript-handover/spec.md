# SPEC-107: A transcript hides every agent when a conversation is handed over

**Risk:** privacy. This spec is made up, to measure the test case agent.

## Requirement

When two agents answer a customer in an email inbox with the "Professional" sender name, the conversation transcript shows only the business. The recipient learns nothing about the agents or their notes to each other.

## Acceptance criteria

- **AC-1:** The transcript shows the inbox's name and support address as the sender of each reply, whichever of the two agents wrote it.
- **AC-2:** The transcript email contains neither the name nor the sign-in address of any of the two agents: not in the headers, the HTML or the text.
- **AC-3:** The transcript contains the customer's question and both replies, in the order in which they were sent.
- **AC-4:** The transcript does not contain a private note that one agent wrote for the other.
- **AC-5:** The transcript is easy to read on a phone.

## Limits

- Email inboxes with the "Professional" sender name only, without a business name of their own.
- An agent who writes their own name in a reply is not covered.
- Chatwoot Community Edition, tested on v4.20.3.
- Synthetic data only.

## Sources

| Source | Used for |
|---|---|
| Made up for this example | Everything |

## Open questions

None.
