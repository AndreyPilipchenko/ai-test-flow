# Not true in Chatwoot v4.20.0: A transcript from a professional inbox shows the business, not the agent

Version: Chatwoot v4.20.0
Test case: TC-002

Setup:
- Prerequisites: Agent B belongs to Account B. Its email inbox "Support B" uses the sender name "Professional" and has a conversation with Customer B that contains "Synthetic question from customer B"
- Test data: Agent "Agent B" with agent.b.private@staff.example.test, business name "Support B", support address support@account-b.example.test, a unique reply text without the agent's name and a unique transcript recipient for each run

Steps:
1. As Agent B, send the unique reply in the conversation
2. Send the conversation transcript to the unique recipient
3. Read the transcript email

Expected result:
- The reply is accepted
- One transcript email arrives
- It contains the customer's question and the agent's reply
- The agent's reply shows "Support B" and the support address as its sender
- The agent's sign-in address is not in the headers, HTML or text
- The name "Agent B" is not in the headers, HTML or text

Actual result:
Error: Expect the name above the agent reply to be "Support B"

expect(received).toBe(expected) // Object.is equality

Expected: "Support B"
Received: "Agent B"

Cause (probable): In Chatwoot v4.20.0 the transcript email for the professional inbox Support B shows the agent name Agent B above the agent reply instead of the business name, which violates AC-2 and AC-3. Chatwoot's own log names Support B as the email sender, so the fault appears to be in the transcript body that Chatwoot renders; nothing in the evidence shows that Mailpit changed a name.
To prove it: Render the conversation_transcript email for this conversation inside Chatwoot, without sending it, and read the name above the agent reply. If it is already Agent B there, Chatwoot is the cause and Mailpit is ruled out. If it is Support B, the name changed after Chatwoot or the test reads it wrongly.

Evidence:
- outcomes.json, line 45: Error: Expect the name above the agent reply to be
- outcomes.json, line 45: Received: \"Agent B\"
- spec.md, line 12: Each agent reply in the transcript shows the inbox's business name and support address as its sender.
- logs/chatwoot-v4-20-0-worker-1.log, line 238: Email sent from Support B <support@account-b.example.test>
