"""Turns a request into Slack messages. Text from outside is only ever shown literally. Uses no network."""
import re
import unicodedata
from collections.abc import Iterator

import texts
from github import REPOSITORIES, Refused, Request, run_link
from inbox import BUTTONS, CHANGES, Message
from texts import APPROVE, REJECT, TEXT_NAMES, TITLE_NAMES, TITLES

# Slack allows 3,000 characters in a text and 50 blocks in a message. The total is kept low, because its limit is not documented.
MAX_TEXT = 2_900
MAX_TOTAL = 11_000
MAX_BLOCKS = 45
MAX_MESSAGES = 10
# Not the name of the button in the watcher's own messages, because its value differs.
INVESTIGATE = "investigate-retest"
RERUN = "rerun"
CHANGE = "request-changes"
CHANGE_KINDS = {"analysis", "file-bug", "create-task"}
MAX_NOTE = 2_000

# Keys with a fixed format, and the address of the Azure DevOps project, which is private too.
REAL_SECRETS = re.compile(
    r"xox[a-z]-[\w-]{8,}|xapp-[\w-]{8,}|gh[a-z]_\w{20,}|github_pat_\w{20,}|PRIVATE KEY-----|dev\.azure\.com|\.visualstudio\.com",
    re.IGNORECASE,
)
SECRETS = re.compile(
    REAL_SECRETS.pattern +
    # The same names as in src/core/redact.ts.
    # Every repetition has a limit, so that a long text cannot stop the bot.
    r"|(?:password|passwd|token|secret|authorization|cookie|api[-_]?key|private[-_]?key)[\w-]{0,50}[\\\"']{0,5}\s{0,5}(?:=>|:|=)\s{0,5}[\\\"']{0,5}"
    r"(?!\[REDACTED\])[^\s,;&\"'\\]{8,}",
    re.IGNORECASE,
)


def check_secrets(text: str, secrets: list[str], form: re.Pattern = SECRETS) -> None:
    squashed = re.sub(r"\s", "", text)
    if form.search(text) or any(re.sub(r"\s", "", secret) in squashed for secret in secrets):
        raise Refused(texts.SECRET)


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
            blocks += fold(texts.FILE.format(path=path, added=added, removed=removed), frame(file, references))
        return [rich("section", words(texts.OPEN_FILES.format(name=name), bold=True)), *blocks]
    lines = len(visible(text).splitlines())
    if lines > 12 or len(text) > 1_000:
        return fold(texts.OPEN_TEXT.format(name=name, lines=lines), frame(text, references))
    return [rich("section", words(name, bold=True)), *frame(text, references)]


def heading(request: Request) -> str:
    return f"{TITLES[request.preview['kind']]}: {request.preview['source']}"


def approval(request: Request, secrets: list[str]) -> list[list[dict]]:
    """The blocks of each message. Only the last one has buttons."""
    preview, kind, references = request.preview, request.preview["kind"], request.preview["references"]
    shown = [preview["title"], preview["text"]]
    shown += [text for part in preview["context"] for text in (part["title"], *(item[name] for item in part["items"] for name in ("text", "quote")))]
    for text in (*shown, "\n".join(shown)):
        check_secrets(text, secrets)

    links = {texts.REQUEST_LINK: run_link(request.owner, request.repository, request.run), **preview["links"]}
    row = [element for name, address in links.items() for element in (link(name, address), words("  |  "))][:-1]
    blocks = [
        header(heading(request)),
        rich("section", words(TITLE_NAMES[kind], bold=True)), *[rich("quote", *linked(piece, references)) for piece in pieces(preview["title"])],
        rich("section", *row),
        *[block for part in preview["context"] for block in section(part, references)],
        *exact_text(kind, preview["text"], references),
    ]
    cases = ", ".join(preview["investigate"])
    more = [words(f"\n{texts.BUTTONS[INVESTIGATE]}", bold=True), words(f" {texts.INVESTIGATE.format(cases=cases)}")] if cases else []
    if kind in CHANGE_KINDS:
        more += [words(f"\n{texts.BUTTONS[CHANGE]}", bold=True), words(f" {texts.REQUEST_CHANGES}")]
    last = [
        {"type": "divider"},
        rich("section", words(f"{texts.NOTHING_YET}\n"), words(texts.BUTTONS["approved"], bold=True), words(f" {APPROVE[kind]}\n"),
             words(texts.BUTTONS["rejected"], bold=True), words(f": {REJECT[kind]}"), *more),
        {"type": "actions", "elements": [
            {**button(request, "approved", "primary"), "confirm": question(request)}, button(request, "rejected", "danger"),
            *([button(request, INVESTIGATE)] if cases else []), *([button(request, CHANGE)] if kind in CHANGE_KINDS else [])]},
        note(texts.ORIGIN.format(starter=request.starter, repository=request.repository, commit=preview["commit"], fingerprint=request.fingerprint)),
    ]
    return in_parts(blocks, last, request.run)


def in_parts(blocks: list[dict], last: list[dict], run: int) -> list[list[dict]]:
    parts = split([*([block] for block in blocks), last], MAX_BLOCKS, MAX_TOTAL)
    if len(parts) > MAX_MESSAGES:
        raise Refused(texts.TOO_LONG.format(number=MAX_MESSAGES))
    if len(parts) > 1:
        parts = [[note((texts.PART if run else texts.PART_ONLY).format(run=run, number=number, all=len(parts))), *part] for number, part in enumerate(parts, 1)]
    return parts


def is_source(address: str, owner: str) -> bool:
    """A file or a test run of the two repositories, or a page of the help center."""
    repository = rf"https://github\.com/{re.escape(owner)}/({'|'.join(map(re.escape, REPOSITORIES))})"
    places = rf"{repository}/blob/[0-9a-f]{{40}}/[\w./-]+(\?plain=1)?(#L\d+(-L\d+)?)?|{repository}/actions/runs/\d+|https://www\.chatwoot\.com/hc/user-guide/[\w./-]+"
    return ".." not in address and re.fullmatch(places, address, re.ASCII) is not None


def answered(message: Message, owner: str, secrets: list[str]) -> list[dict]:
    """The question, then each statement with its quotes and links. All text stays literal."""
    blocks = [rich("section", words(texts.YOUR_QUESTION, bold=True)), *[rich("quote", words(piece)) for piece in pieces(message.question)]]
    for part in message.parts:
        blocks += [rich("section", words(piece)) for piece in pieces(part["text"])]
        for source in part["sources"]:
            if not is_source(source["link"], owner):
                raise Refused(texts.WRONG_LINK)
            blocks += [rich("quote", words(piece)) for piece in pieces(source["quote"])]
            blocks.append(rich("section", link(visible(source["name"])[:300], source["link"])))
    # It may quote text about secrets. The watcher looked for all known ones before.
    for text in (message.question, *(text for part in message.parts for text in (part["text"], *(source[name] for source in part["sources"] for name in ("name", "quote"))))):
        check_secrets(text, secrets, REAL_SECRETS)
    return blocks


def local(message: Message, address: str, secrets: list[str], rerun: Request | None = None, owner: str = "") -> list[list[dict]]:
    """A message of the watcher. Its kind decides about the buttons, never the file. Rerun needs its waiting step."""
    check_secrets(message.text, secrets)
    buttons = [*BUTTONS[message.kind], *([RERUN] if rerun else [])]
    if message.kind in CHANGE_KINDS:
        buttons.insert(1, CHANGE)
    repeated, origin = [], []
    if rerun:
        preview = rerun.preview
        text = f"{preview['title']}\n{preview['text']}"
        check_secrets(text, secrets)
        repeated = exact_text(RERUN, text, preview["references"])
        origin = [note(texts.ORIGIN.format(starter=rerun.starter, repository=rerun.repository, commit=preview["commit"], fingerprint=rerun.fingerprint))]
    blocks = [
        header(texts.LOCAL_TITLES[message.kind].format(run=message.run, finding=message.finding)),
        *(answered(message, owner, secrets) if message.question else []),
        *[rich("section", words(piece)) for piece in pieces(message.text)],
        *([rich("section", link(texts.RUN_LINK, address))] if message.run else []),
        *repeated,
    ]
    explained = [words(part, bold=number % 2 == 0) for name in buttons
                 for number, part in enumerate((texts.BUTTONS[name], f" {texts.LOCAL_BUTTONS[name]}\n"))]  # fmt: skip
    last = [
        {"type": "divider"},
        rich("section", *explained),
        {"type": "actions", "elements": [
            button(rerun, RERUN) if name == RERUN else
            {"type": "button", "action_id": name, "value": f"{message.id}/{message.checksum}", "text": {"type": "plain_text", "text": texts.BUTTONS[name]}}
            for name in buttons]},
        *origin,
    ] if buttons else []
    return in_parts(blocks, last, message.run)


def button(request: Request, state: str, style: str = "") -> dict:
    # The value lets an old message work after a restart, but only for the text that it shows.
    value = f"{request.repository}/{request.run}/{request.fingerprint}"
    if state == CHANGE:
        # The window must open within 3 seconds, too fast to ask GitHub for the finding.
        value += f"/{request.preview['source']}"
    return {"type": "button", "action_id": state, "value": value, "text": {"type": "plain_text", "text": texts.BUTTONS[state]},
            **({"style": style} if style else {})}


def question(request: Request) -> dict:
    """Slack asks this itself, and sends the press only after Yes."""
    kind = request.preview["kind"]
    parts = {"title": f"{TITLES[kind]}?", "text": texts.ASK_AGAIN.format(source=request.preview["source"], action=APPROVE[kind]),
             "confirm": texts.YES, "deny": texts.GO_BACK}
    return {name: {"type": "plain_text", "text": text} for name, text in parts.items()}


def window(key: str) -> dict:
    """Asks what should change. The key leads back to the message."""
    def text(value: str) -> dict:
        return {"type": "plain_text", "text": value}

    choices = [{"value": name, "text": text(texts.BUTTONS[name]), "description": text(texts.CHANGE_CHOICES[name])} for name in CHANGES]
    return {
        "type": "modal", "callback_id": CHANGE, "private_metadata": key,
        "title": text(texts.BUTTONS[CHANGE]), "submit": text(texts.SEND), "close": text(texts.GO_BACK),
        "blocks": [
            {"type": "section", "text": text(texts.CHANGE_COST)},
            {"type": "input", "block_id": "choice", "label": text(texts.WHAT_CHANGES),
             "element": {"type": "radio_buttons", "action_id": "choice", "options": choices}},
            {"type": "input", "block_id": "note", "label": text(texts.YOUR_NOTE), "hint": text(texts.NOTE_HINT),
             "element": {"type": "plain_text_input", "action_id": "note", "multiline": True, "max_length": MAX_NOTE}},
        ],
    }


def warning(repository: str, owner: str, run: int, reason: str) -> list[dict]:
    return [
        header(texts.CANNOT_APPROVE),
        *plain(reason),
        label(f"<{run_link(owner, repository, run)}|{texts.REQUEST_LINK}>\n{texts.NOTHING_DECIDED}"),
    ]


def decided(blocks: list[dict], text: str) -> list[dict]:
    """The same message, with the outcome in place of its buttons."""
    return [*(block for block in blocks if block["type"] != "actions"), *plain(text)]


def without(blocks: list[dict], name: str, text: str) -> list[dict]:
    """The same message with a text in place of one button. The other buttons stay."""
    kept = [{**block, "elements": [item for item in block["elements"] if item.get("action_id") != name]} if block["type"] == "actions" else block
            for block in blocks]
    # Slack refuses a row without buttons.
    return [*(block for block in kept if block.get("elements") != []), *plain(text)]
