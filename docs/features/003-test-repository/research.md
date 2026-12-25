# Research: Test repository

> **Changed on 2026-12-25:** the rows about the submodule, the link update and the harness archive describe the first design. It worked, but is replaced; see [decision 0005](../../decisions/0005-test-repository.md).

Tried on 2026-12-25 in a container without real secrets, with Playwright 1.63.0, `allure-playwright` 3.13.0 and `allure` 3.19.1.

| Question | Decision | Why | Rejected |
|---|---|---|---|
| **How are the repositories connected?** | Git submodule in `ai-test-flow-tests/` | Git itself stores one exact commit. A public submodule needs no key | A package: needs publishing. Downloading in a script: our own link format |
| **Who controls the settings of a run?** | This repository's configuration takes the tests' settings, then sets retries, reporters, traces, pictures and videos itself | Tried: retries and video set in the test project were overruled | Only the test project's file: a test change could switch retries on |
| **Which Playwright runs?** | The one installed in the submodule | Two copies of Playwright in one run stop with an error. The configuration here imports only types | Installing it twice |
| **What if the settings are not loaded?** | The configuration stops if it finds no projects | Seen in the first try: the settings arrived wrapped, were lost without a message, and Playwright searched the wrong folder | Trusting the import |
| **Where does Allure keep secrets?** | Everywhere: step names, error text, parameters, attachments and the error description Playwright adds | Seen with planted values | Masking only attachments |
| **When is masked?** | On the raw files, before the report is built | A report built after masking held none of the planted password, session and token | Masking the finished file |
| **How is the finished report searched?** | As text and with every encoded block decoded | **A plain search found nothing, although the password was there 9 times**, inside Base64 blocks | Plain search |
| **Name and value pairs** | A value is masked if its neighbouring name is secret | Allure stores parameters as `name` and `value`; our masking by field name does not see that | Known secrets only |
| **Values typed into fields** | Every typed value in a step title is masked. In errors and page snapshots, only those of password fields | Seen: `Fill "..."` does not name its field, and failed checks and snapshots show a password field's value | Known secrets only: a password made up by a test would stay visible |
| **Retries set inside a test file** | The report is refused | Seen: such a retry overrules every configuration, and Allure then stores two results for one test | Trusting the configuration alone |
| **Data that is not text** | The report is refused | Pictures, videos, traces and packed files are all switched off, so any such file is unexpected | Unpacking: nothing to unpack today |
| **Pictures after a failure** | None for now | The spec allows them, but never of a page with a password field. Playwright's own setting cannot make that difference | A picture for every failure |
| **Google Analytics** | The block is removed. If it is not found exactly once, the report is refused | Allure 3.19.1 adds it to every report, without a setting to switch it off | Leaving it: opening a report would contact Google |
| **How does a merge reach this repository?** | A workflow on the test repository's `main` | Starts at once, no server | A webhook: needs a hosted server. Dependabot: works on a schedule |
| **How does it get access?** | GitHub's own `create-github-app-token` action, limited to this repository, branches and pull requests | The token ends with the job. The key sits in an environment that only `main` can use | A personal token of the owner: could do much more |
| **How is the link commit made?** | Through GitHub's API, always from the newest `main` of both repositories | No code of either repository is downloaded or run next to the key | Cloning and committing |
| **How do both repositories run the same test steps?** | One shared action here, used by both | Job names stay `checks` and `chatwoot`, which the rules on `main` require | A reusable workflow: changes the names of the checks |
| **Harness archive** | The 19 MB release file is committed in the test repository, checksum recorded | Its setup expects it there, and it stays available if the project disappears | Download address in the lock file |

## Harness

- Version 5.1.0, SHA-256 `a60596e64b738e6c829f443578c0f6aa23c41b18fcff41366ea4bb63ebfc0da0`
- Its own Allure reporter is not used. It builds the report straight from unmasked data.
- It reads our test case file once the status lines are gone. With them it stops at line 17.
- Its tag rule gives a warning for `@TC-001`, not an error.
- Its code without dependencies, images and archive is about 2 MB. Writing tests loads about 90 of its files, 24 of them for Azure DevOps and Jira and 9 for databases, so these parts cannot simply be deleted.
- It had 10 releases between 2026-11-21 and 2026-12-22, one of them a new major version.

### Can it change test cases?

| Way | Finding | Answer |
|---|---|---|
| **Azure DevOps, directly** | `edit-cases` changes title, actions, expected results and step order of the original case | Removed from our copy |
| **Azure DevOps or Jira, publishing** | `test-case-design` creates and updates cases after an approval code is given on the command line. Whoever runs the command can give it | Removed from our copy |
| **Our files** | No code that writes `specs/` was found. The AI agent that uses the harness can still edit any file | Our check from `main`, and the owner's review |
| **Its own protection** | It stops if the case changes while a test is written. A changed case needs a file as proof of acceptance, and its documentation says that the file proves nothing by itself | Useful, but not enough |
| **Its hooks** | Optional, protect no cases, and allow everything if they fail | Not relied on |

### Our own copy, tried

| Question | Result |
|---|---|
| **As a linked folder** | Refused: "not installed in a project" |
| **Installed as real files** | Works, but browser exploration was missing until `bundleDependencies` was removed. Then the same readiness result as the archive |
| **Reading cases** | It reads TC-001 inside its own project, once the status lines are gone. It refuses files outside, so `specs/` must be in the test repository |
| **Its own tests** | The groups for case files, conventions, test writing and case editing: 222 passed in the archive and 222 in our copy. The other groups were not run |
| **Pinned versions** | Without the bundle, 13 indirect packages were slightly newer than in the archive. The lock file pins them |

### Can it exchange cases with Azure DevOps?

Read in its code, not run against Azure DevOps.

| Needed | Found |
|---|---|
| **Read cases with their revision** | Yes. By suite it needs Test Plans, which are paid; by story it does not |
| **Change a case without overwriting a newer edit** | Yes |
| **Create a case from `specs/`** | No. Only from its own design records, linked to an Azure DevOps story |
| **Compare both sides, notice deletions, open a pull request** | No |
| **Run without a person** | No. Each write needs a new approval code, and its records are local files |

### Can it write new cases?

Read, not tried. It drafts cases without Azure DevOps, in the table format we use. It looks for duplicates, maps cases to requirements and requires a second review. It does not use our `TC-001` numbers or write to `specs/`. Its AI works with file access, and its documentation says that the independence of the review cannot be proven.

## Known limits

- Masking finds known secrets and typical secret fields (TD-001).
- The tests run in the same process group as the reporter. A hostile test could still try to disturb it. The owner's review of each test change is the protection.
- **Not tried yet:** the copy inside the test project, the copy after its write commands are removed, writing a complete new test with it, the harness's own verification with this project layout, and Allure with more than two tests.
