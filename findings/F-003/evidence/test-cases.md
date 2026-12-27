# Test cases for SPEC-002

| **1. CASE DETAILS** |  |  |  |  |
|---|---|---|---|---|
| **ID** | **Title** | **Coverage reference** | **Test type** | **Scenario type** |
| TC-002 | A transcript from a professional inbox shows the business, not the agent | AC-1, AC-2, AC-3, AC-4 | Functional | Negative |
| **2. SETUP** |  |  |  |  |
| **Prerequisites** | Agent B belongs to Account B. Its email inbox "Support B" uses the sender name "Professional" and has a conversation with Customer B that contains "Synthetic question from customer B" |  |  |  |
| **Test data** | Agent "Agent B" with agent.b.private@staff.example.test, business name "Support B", support address support@account-b.example.test, a unique reply text without the agent's name and a unique transcript recipient for each run |  |  |  |
| **3. STEPS** | **Step action** | **Step expected result** |  |  |
| **1** | As Agent B, send the unique reply in the conversation | The reply is accepted |  |  |
| **2** | Send the conversation transcript to the unique recipient | One transcript email arrives |  |  |
| **3** | Read the transcript email | It contains the customer's question and the agent's reply |  |  |
| **+** |  | The agent's reply shows "Support B" and the support address as its sender |  |  |
| **+** |  | The agent's sign-in address is not in the headers, HTML or text |  |  |
| **+** |  | The name "Agent B" is not in the headers, HTML or text |  |  |
