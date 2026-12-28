# SPEC-104: Resolved conversations stay resolved

**Risk:** lost work. Agents must be able to trust the list of open conversations.

## Requirement

When an agent resolves a conversation, it is finished and leaves the list of open conversations.

## Acceptance criteria

- **AC-1:** After an agent presses "Resolve", the conversation is no longer in the list with the status "Open", and is in the list with the status "Resolved".
- **AC-2:** When the customer replies to a resolved conversation, it keeps the status "Resolved".
- **AC-3:** An agent can send another reply in a resolved conversation, and the customer receives it.
- **AC-4:** A resolved conversation accepts no new messages from agents.

## Limits

- Email inboxes only, without automation rules and bots.
- Chatwoot Community Edition, tested on v4.20.3.
- Synthetic data only.

## Sources

| Source | Used for |
|---|---|
| Our own addition | All criteria |

## Open questions

None.
