"""Every English text that the bot shows, so that a translation can be added later."""

TITLES = {
    "file-bug": "File a new bug",
    "close-bug": "Close a bug",
    "create-task": "Create an investigation task",
    "merge-spec": "Merge a change of specs or test cases",
}
TITLE_NAMES = {"file-bug": "Title of the bug", "close-bug": "What happens", "create-task": "Title of the task", "merge-spec": "Pull request"}
TEXT_NAMES = {"file-bug": "Exact text of the bug", "close-bug": "Exact closing note", "create-task": "Exact text of the task", "merge-spec": "Exact change",
              "rerun": "What Rerun repeats"}
# What each button does. The second text is shown again after a rejection.
APPROVE = {
    "file-bug": "accepts the finding and files exactly this bug in Azure DevOps.",
    "close-bug": "closes the bug in Azure DevOps with exactly this note.",
    "create-task": "accepts the finding and creates exactly this task in Azure DevOps.",
    "merge-spec": "merges exactly this commit. It becomes the expected behaviour that tests are checked against.",
}
REJECT = {
    "file-bug": "No bug is filed. The finding stays a draft, and nothing is deleted. You can start the request again later.",
    "close-bug": "The bug stays open, and nobody writes to it. You can ask again, for example after another retest.",
    "create-task": "No task is created. The finding stays a draft with an unknown cause. You can start the request again later.",
    "merge-spec": "Nothing is merged. The pull request stays open. Change it, or close it on GitHub, and ask again when it is ready.",
}
BUTTONS = {
    "approved": "Approve", "rejected": "Reject",
    "investigate": "Investigate", "investigate-retest": "Investigate", "continue": "Continue", "keep-private": "Cancel",
    "rerun": "Rerun", "request-changes": "Request changes", "helpful": "Helpful", "wrong": "Wrong", "change-text": "Change the text", "analyse-again": "Analyse again",
}

# Requests on GitHub
INVESTIGATE = ("starts the root cause agent for {cases}. It uses AI and draws additional cost. "
               "This request stays as it is and still waits for Approve or Reject.")
INVESTIGATING = "You pressed Investigate. The watcher starts the analysis, and its result follows as a new message. This request still waits for your answer."
INVESTIGATED = "Investigate was pressed already for this test run. This press changed nothing."
WATCHER_OFF = "The watcher is not running, so nothing was stored. Start agents/root_cause/watch.py on your computer, then press Investigate again."
REQUEST_LINK = "Request on GitHub"
NOTHING_YET = "Nothing has been written yet."
ORIGIN = "Started by {starter} in {repository}\nCommit {commit}\nFingerprint {fingerprint}"
PART = "Run {run}, part {number} of {all}"
PART_ONLY = "Part {number} of {all}"
FILE = "{path}: {added} lines added, {removed} removed"
OPEN_FILES = "{name}. Open every file before you approve"
OPEN_TEXT = "{name}, {lines} lines. Open it before you approve"
ASK_AGAIN = "{source}: this {action} Slack cannot take it back."
YES = "Yes, approve"
GO_BACK = "Go back"
CANNOT_APPROVE = "A waiting step cannot be approved here"
NOTHING_DECIDED = "Nothing was approved or rejected."
WAITING = "Waiting for your answer"
PRESSED = "You pressed {button}. Waiting for GitHub to confirm."
NOTHING_SENT = "{reason}. Nothing was sent. Press again later."
NOT_APPROVED = "Nothing was approved. {reason}."
UNKNOWN_RESULT = "{reason}, so the result is unknown. Look at {link}"
REJECTED = "Rejected. {result}"
ONE_FILE = "The preview must be the single file preview.json"
NOT_READABLE = "The preview cannot be read"
NOT_JSON = "The preview is not valid JSON"
WRONG_FIELDS = "The preview does not have exactly the fields of the contract"
WRONG_VALUE = "A field of the preview has a value that the contract does not allow"
NO_ANSWER = "GitHub did not answer"
HTTP_ERROR = "GitHub answered HTTP {status}"
HTTP_REFUSED = "GitHub refused the request with HTTP {status}"
INSTALLATIONS = "Expected one installation of the app, found {number}"
UNKNOWN_REPOSITORY = "This repository is not known"
NO_LONGER_WAITS = "This request no longer waits"
ONE_ENVIRONMENT = "The run must wait at exactly one environment"
UNKNOWN_WORKFLOW = "The workflow {path} at {environment} is not known"
NOT_FROM_MAIN = "The run does not come from main"
ONE_PREVIEW = "The run must have exactly one preview"
WRONG_KIND = "This workflow may not ask for this kind of approval"
WRONG_STARTER = "The run was started by {starters} with {event}, which is not allowed for this request"
SECRET = "The text seems to contain a secret or the address of the tracker, so it is not shown"
TOO_LONG = "The text is too long for {number} messages. Review it on GitHub"
SLACK_REFUSED = "Slack did not take the complete message. Restart the bot to show it again"
ONLY_OWNER = "Only the owner may decide. Nothing was changed."
ANSWERED = "This request already has an answer, or it is being sent. This press changed nothing."
TEXT_CHANGED = "The text changed after this message was sent"
APPROVED = "Approved. The workflow checks the text again and then does the work. Its result follows in the thread."
ENDED = "The workflow ended with: {result}. Details: {link}"
TOO_LARGE = "The preview is too large"

# Request changes. Slack allows 75 characters in the name and the description of a choice.
REQUEST_CHANGES = "rejects this request and asks the agent for a new version with your note. You choose what it may change."
CHANGE_CHOICES = {
    "change-text": "Only the title and text. Causes, quotes and confidence stay the same.",
    "analyse-again": "A full new analysis. Your note is a hint and never counts as evidence.",
}
CHANGE_COST = "The agent makes a new version. It uses AI and draws additional cost."
WHAT_CHANGES = "What should change?"
YOUR_NOTE = "Your note"
NOTE_HINT = "At most 2,000 characters. The AI reads it. It is never published."
SEND = "Send"
CHOICE_MISSING = "Choose one of the two."
NOTE_MISSING = "Write a note, so that the agent knows what to change."
NOTE_TOO_LONG = "The note has {number} characters. At most 2,000 are allowed."
NOTE_SECRET = "The note seems to contain a secret or the address of the tracker. Remove it, then send again."
CHANGES_USED = "{finding} already had {number} for changes, and more are not allowed. Use one of the other buttons."
WINDOW_FAILED = "Slack did not open the window. Nothing was changed. Press Request changes again."
WINDOW_OLD = "The bot was restarted after this window opened. Copy your note, close the window and press Request changes again."
REJECTED_FOR_CHANGES = "The request is rejected on GitHub, so its text can no longer be approved. {stored}"
NOTE_LOST = "Your note was not stored, because its file could not be written. No new version follows. Start the request again on GitHub."
NOTE_NOT_PASSED = "Your note was not passed to the agent. Here it is again:"

# Messages of the watcher
LOCAL_TITLES = {
    "alert": "A test run failed, and no analysis was started",
    "known": "A test run failed only with known failures",
    "question": "A test run failed. Start the analysis?",
    "remaining": "Some tests were not analysed. Continue the analysis?",
    "analysis": "Finished analysis: {finding}",
    "notice": "Result of your answer",
    "stats": "How the agent worked",
    "answer": "Answer from the knowledge base",
    "no-answer": "No answer to your question",
}
LOCAL_BUTTONS = {
    "investigate": "starts the root cause agent for the new failures of this run. It uses AI and draws additional cost. Without a press, nothing starts.",
    "continue": "publishes exactly this draft on a public branch. A bug or task still needs your Approve on its exact text.",
    "keep-private": "publishes nothing and deletes nothing. The draft stays on your computer. Use it for a possible new vulnerability.",
    "helpful": "counts the answer as useful.",
    "wrong": "counts it as wrong. Both only count in the metrics. They approve and change nothing.",
    "request-changes": "asks the agent for a new version with your note. You choose what it may change. This draft stays on your computer.",
    "rerun": "runs the same tests once more, with the same version and commit, to see whether the failure is stable. "
             "The failed run and its finding stay as they are. A rerun cannot close a bug.",
}
RUN_LINK = "Test run on GitHub"
RERUN_APPROVED = "You pressed Rerun. The same tests run again on GitHub. The result follows in the thread."
NOT_REPEATED = "Nothing was repeated. {reason}."
RERUN_PASSED = "The rerun passed, so the behaviour is intermittent. The failed run, its evidence and its finding are unchanged. Details: {link}"
RERUN_ENDED = "The rerun ended with: {result}. Either a test failed again, or the workflow stopped before the tests. Details: {link}"
STORED = "You pressed {button}. Your answer is stored and waits for the watcher. If the watcher is not running, start it."
NOT_STORED = "Nothing was stored. {reason}."
STORE_FAILED = "Your answer was not stored, because its file could not be written. Press again later."
STATS_ONLY_OWNER = "Only the owner can see the statistics."
STATS_USAGE = "Type /stats for the last analysis, or /stats F-003 for one finding."
STATS_ASKED = "The watcher collects the statistics. They follow in the approvals channel in a few seconds, visible only to you."
STATS_WATCHER_OFF = "The watcher is not running, so nothing was asked. Start agents/root_cause/watch.py on your computer, then type /stats again."
STATS_FAILED = "Your question was not stored, because its file could not be written. Try again later."
ASK_ONLY_OWNER = "Only the owner can ask."
ASK_USAGE = "Type /ask and your question, for example: /ask May a transcript show the agent's email address?"
ASK_TOO_LONG = "The question has {number} characters. At most 1,000 are allowed."
ASK_SECRET = "The question seems to contain a secret or the address of the tracker. Nothing was stored. Remove it, then ask again."
ASK_ASKED = "The watcher looks for the answer. It uses AI and draws additional cost. The answer follows in the approvals channel, usually within a minute."
ASK_WATCHER_OFF = "The watcher is not running, so nothing was asked. Start agents/root_cause/watch.py on your computer, then ask again."
COUNTED = "You pressed {button}. It counts in the metrics and changes nothing else."
YOUR_QUESTION = "Your question"
WRONG_LINK = "A link leads to a place that is not allowed"
CANNOT_SHOW = "A message of the watcher cannot be shown"
SLACK_REFUSED_LOCAL = "Slack did not take the complete message. Read the file in agent-runs/inbox"
LOCAL_TOO_LARGE = "The file is too large"
LOCAL_WRONG = "The file does not have the form of the contract"
LOCAL_CHANGED = "The message is gone or changed after it was sent"
LOCAL_NO_BUTTON = "This message does not have this button"
