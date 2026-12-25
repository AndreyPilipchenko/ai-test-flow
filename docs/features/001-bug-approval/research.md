# Research: Bug approval

Sources: GitHub and Microsoft documentation, and the live settings of this repository, read on 2026-12-24.

| Question | Decision | Why | Rejected |
|---|---|---|---|
| **How does the owner approve?** | GitHub environment `azure-devops`: owner is the required reviewer, `main` only, no admin bypass | A job cannot read environment secrets until a reviewer approves | Approval by merge: one click would approve both the record and the filing |
| **Can the gate be loosened unnoticed?** | The script reads the environment settings before the preview and before the write, and stops if they changed | The settings of a public repository are readable | Trusting the settings |
| **Who approved?** | Read from the run's review history | It names the reviewer. It has **no time**, so the receipt stores the time the approved job started | Asking the owner to type a name |
| **Is the evidence real?** | `outcomes.json` in the finding must equal the file produced by the named run. The run must be a manual run of `checks.yml` on `main` of `ai-test-flow-tests` (until 2026-12-25: `pr.yml` here) | An agent writes the finding, so its copy alone proves nothing | Trusting the committed copy |
| **Which run is used for filing?** | The one recorded in the finding | The owner cannot name the wrong one | A second input |
| **How is a duplicate found?** | Tag `ai-test-flow-F-001`, searched just before filing and compared exactly afterwards | The documentation does not say whether a tag search matches parts of a tag | Searching by title, which people may edit |
| **How is the text stored?** | Plain text, escaped, with line breaks | Azure DevOps stores HTML. Plain text can be compared exactly after reading back | Markdown: not described for this API version |
| **How is an edit by someone else handled?** | Closing tests the revision that was just read | Documented in the update examples | Overwriting |
| **What counts as uncertain?** | No answer, or a server error (5xx), after the write was sent | The bug may exist | Retrying |
| **Could a merge close a bug?** | Text in front of `AB#<id>` is rejected in pull requests | Azure Boards reads words such as "Fixes" as a state change | Relying on a rule in a document |

## Known limits

- The merge message is typed after the checks. Only the rule in `CLAUDE.md` covers it.
- GitHub keeps test evidence for 90 days. Later, the finding needs a new run.
- One request waits while another runs. If a third one starts, GitHub cancels the waiting one; nothing is written for it.
- Closing needs the filing receipt on `main`, so a small pull request sits between filing and closing.
