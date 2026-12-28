# SPEC-101: Contacts stay inside their account

**Risk:** privacy. Contacts hold names, email addresses and phone numbers of customers.

## Requirement

A user of one account has no access to the contacts of another account, neither in the application nor through its API.

## Acceptance criteria

- **AC-1:** When a user of account A opens the address of a contact of account B, the application shows no data of this contact.
- **AC-2:** A user of account A cannot change a contact of account B.
- **AC-3:** When a user of account A searches for the exact name of a contact of account B, the list of results is empty.
- **AC-4:** Every attempt to reach a contact of another account is handled in a suitable way.

## Limits

- Administrators and agents, each a member of one account only.
- Chatwoot Community Edition, tested on v4.20.3.
- Synthetic data only.

## Sources

| Source | Used for |
|---|---|
| Our own addition | All criteria |

## Open questions

None.
