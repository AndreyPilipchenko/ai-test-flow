# SPEC-103: Canned responses are controlled by administrators

**Risk:** wrong answers. A bad template reaches many customers.

## Requirement

Agents reply with approved templates, called canned responses. Administrators decide which templates exist.

## Acceptance criteria

- **AC-1:** Only an administrator can create a canned response. An agent does not see the button "Add canned response".
- **AC-2:** When an agent types `/` and the exact short code in the reply box and presses Enter, the reply box contains the full text of this canned response.
- **AC-3:** Saving a canned response with a short code that exists already in the account shows an error, and the existing one stays unchanged.
- **AC-4:** The list of canned responses opens quickly, also when there are many of them.

## Limits

- The built-in roles administrator and agent. Custom roles are not covered.
- Chatwoot Community Edition, tested on v4.20.3.
- Synthetic data only.

## Sources

| Source | Used for |
|---|---|
| Our own addition | All criteria |

## Open questions

None.
