"""Turns a request into Slack messages. Text from outside is only ever shown literally. Uses no network."""
import re
import unicodedata
from collections.abc import Iterator

from github import Refused, Request, run_link

TITLES = {
    "file-bug": "File a new bug",
    "close-bug": "Close a bug",
    "create-task": "Create an investigation task",
    "merge-spec": "Merge a change of specs or test cases",
}
TITLE_NAMES = {"file-bug": "Title of the bug", "close-bug": "What happens", "create-task": "Title of the task", "merge-spec": "Pull request"}
TEXT_NAMES = {"file-bug": "Exact text of the bug", "close-bug": "Exact closing note", "create-task": "Exact text of the task", "merge-spec": "Exact change"}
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


def pieces(text: str, longest: int = MAX_TEXT) -> list[str]:
    """The complete text in parts, split at line ends where possible."""
    parts: list[str] = []
    for line in visible(text).splitlines(keepends=True):
        for start in range(0, len(line), longest):
            piece = line[start:start + longest]
            if parts and len(parts[-1]) + len(piece) <= longest:
                parts[-1] += piece
            else:
                parts.append(piece)
    return parts


def plain(text: str) -> list[dict]:
    """Blocks that Slack does not format. An escaped character has at most 5 characters."""
    return [{"type": "section", "text": {"type": "plain_text", "text": escape(piece), "emoji": False}} for piece in pieces(text, MAX_TEXT // 5)]


def label(text: str) -> dict:
    """Only for texts of the bot itself."""
    return {"type": "section", "text": {"type": "mrkdwn", "text": text, "verbatim": True}}


def header(text: str) -> dict:
    return {"type": "header", "text": {"type": "plain_text", "text": text, "emoji": False}}


def note(text: str) -> dict:
    return {"type": "context", "elements": [{"type": "plain_text", "text": text, "emoji": False}]}


# In rich text, Slack takes a text element literally: only the elements below can be a link or bold.
def rich(kind: str, *elements: dict) -> dict:
    return {"type": "rich_text", "elements": [{"type": f"rich_text_{kind}", "elements": list(elements)}]}


def words(text: str, **style: bool) -> dict:
    return {"type": "text", "text": text, **({"style": style} if style else {})}


def link(name: str, address: str) -> dict:
    return {"type": "link", "url": address, "text": name}


def linked(text: str, references: dict[str, str]) -> list[dict]:
    """The same words, where names like AC-1 lead to their text. The addresses come from the workflow."""
    if not references:
        return [words(text)]
    names = "|".join(map(re.escape, references))
    parts = re.split(rf"(?<![\w-])({names})(?![\w-])", text)
    return [link(part, references[part]) if number % 2 else words(part) for number, part in enumerate(parts) if part]


def frame(text: str, references: dict[str, str]) -> list[dict]:
    return [rich("preformatted", *linked(piece, references)) for piece in pieces(text)]


def walk(value: object) -> Iterator[dict]:
    if isinstance(value, dict):
        yield value
    for child in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
        yield from walk(child)


def size(blocks: list[dict]) -> int:
    return sum(len(item["text"]) for item in walk(blocks) if isinstance(item.get("text"), str))


def count(blocks: list[dict]) -> int:
    return sum(1 + len(block.get("child_blocks", [])) for block in blocks)


def split(groups: list[list[dict]], most: int, total: int) -> list[list[dict]]:
    """Puts the groups together, in order, without going over either limit."""
    parts: list[list[dict]] = [[]]
    for group in groups:
        if parts[-1] and (count(parts[-1] + group) > most or size(parts[-1] + group) > total):
            parts.append([])
        parts[-1] += group
    return parts


def fold(title: str, blocks: list[dict]) -> list[dict]:
    """Closed until the reader opens it. Slack allows 10 blocks inside."""
    parts = split([[block] for block in blocks], 10, MAX_TOTAL - 500)
    return [{
        "type": "container", "width": "full", "is_collapsible": True, "default_collapsed": True, "child_blocks": part,
        "title": {"type": "plain_text", "emoji": False, "text": escape(title + (f" ({number} of {len(parts)})" if len(parts) > 1 else ""))[:150]},
    } for number, part in enumerate(parts, 1)]


def section(content: dict, references: dict[str, str]) -> list[dict]:
    blocks = []
    for item in content["items"]:
        parts = pieces(item["text"])
        blocks += [rich("section", *linked(part, references)) for part in parts]
        if item["link"]:
            blocks.append(rich("section", link(item["name"], item["link"])))
        blocks += [rich("quote", *linked(part, references)) for part in pieces(item["quote"])]
    # One block for many short items, because Slack limits the number of blocks.
    joined: list[dict] = []
    for block in blocks:
        if joined and size([joined[-1], block]) <= MAX_TEXT:
            joined[-1]["elements"] += block["elements"]
        else:
            joined.append(block)
    if content["folded"]:
        return fold(content["title"], joined)
    return [rich("section", words(visible(content["title"]), bold=True)), *joined]


def exact_text(kind: str, text: str, references: dict[str, str]) -> list[dict]:
    """The complete text of the approval. A long one is folded, and its title says so."""
    name = TEXT_NAMES[kind]
    if kind == "merge-spec":
        blocks = []
        # Inside a file, every line starts with a sign or a space, so this can only be the start of a file.
        for file in filter(None, re.split(r"^(?=diff --git )", text, flags=re.MULTILINE)):
            path = visible(file.splitlines()[0]).rpartition(" b/")[2][-80:]
            changes = file.partition("\n@@")[2]
            added, removed = (len(re.findall(rf"^[{sign}]", changes, re.MULTILINE)) for sign in "+-")
            blocks += fold(f"{path}: {added} lines added, {removed} removed", frame(file, references))
        return [rich("section", words(f"{name}. Open every file before you approve", bold=True)), *blocks]
    lines = len(visible(text).splitlines())
    if lines > 12 or len(text) > 1_000:
        return fold(f"{name}, {lines} lines. Open it before you approve", frame(text, references))
    return [rich("section", words(name, bold=True)), *frame(text, references)]


def heading(request: Request) -> str:
    return f"{TITLES[request.preview['kind']]}: {request.preview['source']}"


def approval(request: Request, secrets: list[str]) -> list[list[dict]]:
    """The blocks of each message. Only the last one has buttons."""
    preview, kind, references = request.preview, request.preview["kind"], request.preview["references"]
    texts = [preview["title"], preview["text"]]
    texts += [text for part in preview["context"] for text in (part["title"], *(item[name] for item in part["items"] for name in ("text", "quote")))]
    for text in (*texts, "\n".join(texts)):
        check_secrets(text, secrets)

    links = {"Request on GitHub": run_link(request.owner, request.repository, request.run), **preview["links"]}
    row = [element for name, address in links.items() for element in (link(name, address), words("  |  "))][:-1]
    blocks = [
        header(heading(request)),
        rich("section", words(TITLE_NAMES[kind], bold=True)), *[rich("quote", *linked(piece, references)) for piece in pieces(preview["title"])],
        rich("section", *row),
        *[block for part in preview["context"] for block in section(part, references)],
        *exact_text(kind, preview["text"], references),
    ]
    last = [
        {"type": "divider"},
        rich("section", words("Nothing has been written yet.\n"), words("Approve", bold=True), words(f" {APPROVE[kind]}\n"),
             words("Reject", bold=True), words(f": {REJECT[kind]}")),
        {"type": "actions", "elements": [
            {**button(request, "approved", "Approve", "primary"), "confirm": question(request)}, button(request, "rejected", "Reject", "danger")]},
        note(f"Started by {request.starter} in {request.repository}\nCommit {preview['commit']}\nFingerprint {request.fingerprint}"),
    ]
    parts = split([*([block] for block in blocks), last], MAX_BLOCKS, MAX_TOTAL)
    if len(parts) > MAX_MESSAGES:
        raise Refused(f"The text is too long for {MAX_MESSAGES} messages. Review it on GitHub")
    if len(parts) > 1:
        parts = [[note(f"Run {request.run}, part {number} of {len(parts)}"), *part] for number, part in enumerate(parts, 1)]
    return parts


def button(request: Request, state: str, text: str, style: str) -> dict:
    # The value lets an old message work after a restart, but only for the text that it shows.
    value = f"{request.repository}/{request.run}/{request.fingerprint}"
    return {"type": "button", "action_id": state, "value": value, "style": style, "text": {"type": "plain_text", "text": text}}


def question(request: Request) -> dict:
    """Slack asks this itself, and sends the press only after Yes."""
    kind = request.preview["kind"]
    texts = {"title": f"{TITLES[kind]}?", "text": f"{request.preview['source']}: this {APPROVE[kind]} Slack cannot take it back.",
             "confirm": "Yes, approve", "deny": "Go back"}
    return {name: {"type": "plain_text", "text": text} for name, text in texts.items()}


def warning(repository: str, owner: str, run: int, reason: str) -> list[dict]:
    return [
        header("A waiting step cannot be approved here"),
        *plain(reason),
        label(f"<{run_link(owner, repository, run)}|Request on GitHub>\nNothing was approved or rejected."),
    ]


def decided(blocks: list[dict], text: str) -> list[dict]:
    """The same message, with the outcome in place of its buttons."""
    return [*(block for block in blocks if block["type"] != "actions"), *plain(text)]
