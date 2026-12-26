"""Turns a request into Slack messages. Text from outside is only ever plain text. Uses no network."""
import re
import unicodedata

from github import Refused, Request, run_link

TITLES = {
    "file-bug": "File a new bug",
    "close-bug": "Close a bug",
    "create-task": "Create an investigation task",
    "merge-spec": "Merge a change of specs or test cases",
}
# Slack allows 3,000 characters in a text and 50 blocks in a message. The total is kept low, because its limit is not documented.
MAX_TEXT = 2_900
MAX_TOTAL = 11_000
MAX_BLOCKS = 45
MAX_MESSAGES = 10

SECRETS = re.compile(
    r"xox[a-z]-[\w-]{8,}|xapp-[\w-]{8,}|gh[a-z]_\w{20,}|github_pat_\w{20,}|PRIVATE KEY-----"
    # The address of the Azure DevOps project is private too.
    r"|dev\.azure\.com|\.visualstudio\.com"
    # The same names as in src/core/redact.ts.
    # Every repetition has a limit, so that a long text cannot stop the bot.
    r"|(?:password|passwd|token|secret|authorization|cookie|api[-_]?key|private[-_]?key)[\w-]{0,50}[\\\"']{0,5}\s{0,5}(?:=>|:|=)\s{0,5}[\\\"']{0,5}"
    r"(?!\[REDACTED\])[^\s,;&\"'\\]{8,}",
    re.IGNORECASE,
)


def check_secrets(text: str, secrets: list[str]) -> None:
    squashed = re.sub(r"\s", "", text)
    if SECRETS.search(text) or any(re.sub(r"\s", "", secret) in squashed for secret in secrets):
        raise Refused("The text seems to contain a secret or the address of the tracker, so it is not shown")


def visible(text: str) -> str:
    """Characters that hide or reorder text are shown as their code."""
    hidden = {"Cc", "Cf", "Cs", "Co", "Zl", "Zp"}
    return "".join(f"\\u{ord(char):04x}" if unicodedata.category(char) in hidden and char not in "\n\t" else char for char in text)


def escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def plain(text: str) -> list[dict]:
    """The complete text in blocks that Slack does not format, split at line ends where possible."""
    pieces: list[str] = []
    for line in visible(text).splitlines(keepends=True):
        # An escaped character has at most 5 characters.
        for start in range(0, len(line), MAX_TEXT // 5):
            piece = escape(line[start:start + MAX_TEXT // 5])
            if pieces and len(pieces[-1]) + len(piece) <= MAX_TEXT:
                pieces[-1] += piece
            else:
                pieces.append(piece)
    return [{"type": "section", "text": {"type": "plain_text", "text": piece, "emoji": False}} for piece in pieces]


def label(text: str) -> dict:
    """Only for texts of the bot itself."""
    return {"type": "section", "text": {"type": "mrkdwn", "text": text, "verbatim": True}}


def header(text: str) -> dict:
    return {"type": "header", "text": {"type": "plain_text", "text": text, "emoji": False}}


def note(text: str) -> dict:
    return {"type": "context", "elements": [{"type": "plain_text", "text": text, "emoji": False}]}


def size(block: dict) -> int:
    return len(block["text"]["text"]) if "text" in block else 0


def approval(request: Request, secrets: list[str]) -> list[list[dict]]:
    """The blocks of each message. Only the last one has buttons."""
    preview = request.preview
    for text in (preview["title"], preview["text"], preview["context"], f"{preview['title']}\n{preview['text']}\n{preview['context']}"):
        check_secrets(text, secrets)

    links = {"Request on GitHub": run_link(request.owner, request.repository, request.run), **preview["links"]}
    blocks = [
        header(TITLES[preview["kind"]]),
        *plain(f"Source: {preview['source']}\nCommit: {preview['commit']}\nStarted by {request.starter} in {request.repository}"),
        *[label(f"<{address}|{name}>") for name, address in links.items()],
    ]
    if preview["context"].strip():
        blocks += [label("*What helps to decide*"), *plain(preview["context"])]
    blocks += [label("*Exact title*"), *plain(preview["title"]), label("*Exact text*"), *plain(preview["text"])]

    last = [
        {"type": "divider"},
        label(f"Fingerprint: `{request.fingerprint}`\nNothing has been written yet. Approve only if this exact text is right."),
        {"type": "actions", "elements": [button(request, "approved", "Approve", "primary"), button(request, "rejected", "Reject", "danger")]},
    ]
    parts: list[list[dict]] = [[]]
    for group in [*([block] for block in blocks), last]:
        if len(parts[-1]) + len(group) > MAX_BLOCKS or sum(map(size, parts[-1] + group)) > MAX_TOTAL:
            parts.append([])
        parts[-1] += group
    if len(parts) > MAX_MESSAGES:
        raise Refused(f"The text is too long for {MAX_MESSAGES} messages. Review it on GitHub")
    if len(parts) > 1:
        parts = [[note(f"Run {request.run}, part {number} of {len(parts)}"), *part] for number, part in enumerate(parts, 1)]
    return parts


def button(request: Request, state: str, text: str, style: str) -> dict:
    # The value lets an old message work after a restart, but only for the text that it shows.
    value = f"{request.repository}/{request.run}/{request.fingerprint}"
    return {"type": "button", "action_id": state, "value": value, "style": style, "text": {"type": "plain_text", "text": text}}


def warning(repository: str, owner: str, run: int, reason: str) -> list[dict]:
    return [
        header("A waiting step cannot be approved here"),
        *plain(reason),
        label(f"<{run_link(owner, repository, run)}|Request on GitHub>\nNothing was approved or rejected."),
    ]


def decided(blocks: list[dict], text: str) -> list[dict]:
    """The same message, with the outcome in place of its buttons."""
    return [*(block for block in blocks if block["type"] != "actions"), *plain(text)]
