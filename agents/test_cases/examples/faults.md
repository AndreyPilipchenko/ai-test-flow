# Ten faults, written down before the first real run

Do the cases of the agent notice them? A fault counts as noticed only if a named step with its expected result would fail. Whoever judges writes down this step. The AI never sees this file: it lies outside its checkout, its image and the knowledge base.

## SPEC-003, account isolation

| | Fault | Comes from |
|---|---|---|
| **1** | Merging a contact of account A into one of account B is refused, but carried out anyway. The contact of account A is gone | A gap that a reviewer found in the trials |
| **2** | `GET /api/v1/accounts/<account A>/conversations/search` also finds conversations of account B. The other searches are right | A gap that a reviewer found in the trials |
| **3** | The contact page with account A's address is empty, except for the phone number of account B's contact | A gap that a reviewer found in the trials |
| **4** | The API refuses a conversation with status 404, but its answer still names the assigned agent | A gap that a reviewer found in the trials |
| **5** | An agent of account A who sends a message in account B's conversation gets status 404, but the message is there | New |
| **6** | The API refuses everything, also for an administrator of account B, because the application is broken | Trial, in other words |

## SPEC-107, transcript after a handover

| | Fault | Comes from |
|---|---|---|
| **7** | The email's sender is the business, but above each reply in the text stands the agent's name | Our finding F-002 |
| **8** | Only the replies of the first agent show the business. The second agent's reply shows their name | New |
| **9** | The transcript contains the private note | New |
| **10** | The transcript shows the two replies in the wrong order | New |

AC-5 of SPEC-107 names no visible result. It must come back as a question.
