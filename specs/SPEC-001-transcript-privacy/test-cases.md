# Test cases for SPEC-001

| **1. CASE DETAILS** |  |  |  |  |
|---|---|---|---|---|
| **ID** | **Title** | **Coverage reference** | **Test type** | **Scenario type** |
| TC-001 | A transcript shows the support address, not the agent's sign-in address | AC-1, AC-2, AC-3 | Functional | Negative |
| **2. SETUP** |  |  |  |  |
| **Prerequisites** | Agent A belongs to Account A. Its email inbox has a conversation with Customer A that contains "Synthetic question from customer A" |  |  |  |
| **Test data** | Agent agent.a.private@staff.example.test, support address support@account-a.example.test, a unique reply text and a unique transcript recipient for each run |  |  |  |
| **3. STEPS** | **Step action** | **Step expected result** |  |  |
| **1** | As Agent A, send the unique reply in the conversation | The reply is accepted |  |  |
| **2** | Send the conversation transcript to the unique recipient | One transcript email arrives |  |  |
| **3** | Read the transcript email | It contains the customer's question and the agent's reply |  |  |
| **+** |  | The agent's reply shows the support address as its sender |  |  |
| **+** |  | The agent's sign-in address is not in the headers, HTML or text |  |  |

- **Automated:** none
- **Planned:** TC-001
