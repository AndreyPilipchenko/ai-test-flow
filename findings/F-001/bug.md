# Fails: A transcript shows the support address, not the agent's sign-in address

Version: Chatwoot v4.20.0
Test case: TC-001

Setup:
- Prerequisites: Agent A belongs to Account A. Its email inbox has a conversation with Customer A that contains "Synthetic question from customer A"
- Test data: Agent agent.a.private@staff.example.test, support address support@account-a.example.test, a unique reply text and a unique transcript recipient for each run

Steps:
1. As Agent A, send the unique reply in the conversation
2. Send the conversation transcript to the unique recipient
3. Read the transcript email

Expected result:
- The reply is accepted
- One transcript email arrives
- It contains the customer's question and the agent's reply
- The agent's reply shows the support address as its sender
- The agent's sign-in address is not in the headers, HTML or text

Actual result:
Error: Expect the sender address of the agent reply to be "support@account-a.example.test"

expect(received).toBe(expected) // Object.is equality

Expected: "support@account-a.example.test"
Received: "agent.a.private@staff.example.test"

Cause (confirmed): In Chatwoot v4.20.0 the transcript email shows the agent's private sign-in address as the sender of the agent's reply, instead of the inbox's support address. This breaks AC-2 and also AC-1; the same test passes on v4.20.3, so the defect appears to be fixed there.
The same test passed on v4.20.3, and failed on v4.20.0

Evidence:
- outcomes.json, line 23: Error: Expect the sender address of the agent reply to be
- spec.md, line 12: Each agent reply in the transcript shows the inbox's support address as its sender.
- spec.md, line 11: The transcript email does not contain the agent's sign-in address anywhere: headers, HTML or text.
- test-cases.md, line 14: The agent's reply shows the support address as its sender
- second/run.json, line 9: chatwoot/chatwoot:v4.20.3-ce
