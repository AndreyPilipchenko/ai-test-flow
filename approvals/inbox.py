"""Reads the messages of the watcher and stores the owner's answers. The files are data; they decide nothing.

Contract: docs/features/004-slack-approvals/contracts/local-messages.md
"""
import hashlib
import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import texts
from github import MAX_BYTES, Refused

# The answers for the watcher of each kind.
BUTTONS = {"alert": (), "known": (), "question": ("investigate",), "remaining": ("investigate",), "analysis": ("continue", "keep-private"), "notice": (), "stats": (),
           "answer": ("helpful", "wrong"), "no-answer": ()}
# Rerun is answered on GitHub, so it is not one of them.
RERUN_KINDS = {"alert", "question", "analysis"}
# The two answers of the window of Request changes.
CHANGES = ("change-text", "analyse-again")
REQUIRED = {"id", "kind", "run", "text"}
# The watcher renews its sign every few seconds.
WATCHER_SECONDS = 120


@dataclass(frozen=True)
class Message:
    id: str
    kind: str
    run: int
    text: str
    finding: str
    fingerprint: str
    checksum: str
    question: str = ""
    # The parts of an answer, each with its sources.
    parts: tuple[dict, ...] = ()


def are_parts(value: object) -> bool:
    def fits(item: object, **fields: type) -> bool:
        return isinstance(item, dict) and item.keys() == fields.keys() and all(isinstance(item[name], kind) for name, kind in fields.items())

    return isinstance(value, list) and all(fits(part, text=str, sources=list) and part["text"].strip()
                                           and all(fits(source, name=str, quote=str, link=str) and source["name"].strip() for source in part["sources"]) for part in value)


class Inbox:
    def __init__(self, folder: Path):
        self.folder = folder

    def new(self) -> list[Path]:
        """Messages that were not shown yet, oldest first."""
        paths = [path for path in self.folder.glob("*.json") if not path.name.endswith(".answer.json") and not self.mark(path).exists()]
        return sorted(paths, key=lambda path: (path.stat().st_mtime_ns, path.name))

    def mark(self, path: Path) -> Path:
        return path.with_name(f"{path.name}.shown")

    def mark_shown(self, path: Path) -> None:
        self.mark(path).touch()

    def load(self, path: Path) -> Message:
        with path.open("rb") as file:
            data = file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise Refused(texts.LOCAL_TOO_LARGE)
        try:
            content = json.loads(data)
        except (ValueError, RecursionError) as error:
            raise Refused(texts.LOCAL_WRONG) from error
        # An unknown field is refused, because the owner would not see it.
        if not isinstance(content, dict) or not REQUIRED <= content.keys() <= REQUIRED | {"finding", "fingerprint", "question", "parts"}:
            raise Refused(texts.LOCAL_WRONG)
        # An unknown kind can be anything, also a list.
        asked = content["kind"] in ("answer", "no-answer")
        question, parts = content.get("question", ""), content.get("parts", [])
        if ({"question", "parts"} & content.keys()) != ({"question", "parts"} if asked else set()) or asked and not (isinstance(question, str) and question.strip() and are_parts(parts)):
            raise Refused(texts.LOCAL_WRONG)
        finding, fingerprint = content.get("finding", ""), content.get("fingerprint", "")
        valid = (
            all(isinstance(value, str) for value in (content["id"], content["kind"], content["text"], finding, fingerprint))
            and re.fullmatch(r"[A-Za-z0-9-]{1,100}", content["id"]) and path.name == f"{content['id']}.json"
            and content["kind"] in BUTTONS and type(content["run"]) is int
            # Statistics belong to no single run, and a notice may be about a draft whose run is not known.
            and (content["run"] == 0 if content["kind"] == "stats" or asked else content["run"] >= (0 if content["kind"] == "notice" else 1)) and content["text"].strip()
            and re.fullmatch(r"F-\d+" if content["kind"] == "analysis" else "" if asked else r"(F-\d+)?", finding, re.ASCII)
            and re.fullmatch(r"[0-9a-f]{64}" if content["kind"] == "analysis" else "", fingerprint)
        )
        if not valid:
            raise Refused(texts.LOCAL_WRONG)
        return Message(content["id"], content["kind"], content["run"], content["text"], finding, fingerprint, hashlib.sha256(data).hexdigest(), question, tuple(parts))

    def answer(self, name: str, value: str, note: str = "") -> bool:
        """Stores the first answer, and returns False for every later one. The caller lets in one press at a time."""
        id, _, checksum = value.partition("/")
        if not re.fullmatch(r"[A-Za-z0-9-]{1,100}", id):
            raise Refused(texts.LOCAL_CHANGED)
        target = self.folder / f"{id}.answer.json"
        if target.exists():
            return False
        try:
            message = self.load(self.folder / f"{id}.json")
        except FileNotFoundError as error:
            raise Refused(texts.LOCAL_CHANGED) from error
        if message.checksum != checksum:
            raise Refused(texts.LOCAL_CHANGED)
        if name not in (CHANGES if note and message.kind == "analysis" else BUTTONS[message.kind]):
            raise Refused(texts.LOCAL_NO_BUTTON)
        content = {"id": id, "answer": name, "time": datetime.now(UTC).isoformat(timespec="seconds")}
        if message.fingerprint:
            content["fingerprint"] = message.fingerprint
        if note:
            content |= {"finding": message.finding, "note": note}
        self.store(target, content)
        return True

    def finding(self, value: str) -> str:
        """The finding of an analysis, or nothing if it was answered already."""
        id, _, checksum = value.partition("/")
        if (self.folder / f"{id}.answer.json").exists():
            return ""
        try:
            message = self.load(self.folder / f"{id}.json")
        except OSError as error:
            raise Refused(texts.LOCAL_CHANGED) from error
        if message.checksum != checksum:
            raise Refused(texts.LOCAL_CHANGED)
        return message.finding

    def changes(self, finding: str) -> int:
        """How often changes were requested for a finding. Answers are never deleted, so a restart changes nothing. The watcher marks those that do not count."""
        answers = [json.loads(path.read_text(encoding="utf-8")) for path in self.folder.glob("*.answer.json")]
        return sum(answer["answer"] in CHANGES and answer["finding"] == finding and answer.get("counts", True) for answer in answers)

    def change(self, name: str, finding: str, run: int, fingerprint: str, note: str) -> None:
        """Passes on a note for a request on GitHub, which must be rejected already."""
        id = f"change-{uuid4().hex[:12]}"
        self.store(self.folder / f"{id}.answer.json", {"id": id, "answer": name, "finding": finding, "run": run, "note": note, "fingerprint": fingerprint,
                                                       "time": datetime.now(UTC).isoformat(timespec="seconds")})  # fmt: skip

    def watched(self) -> bool:
        """Whether the watcher runs. A crash is noticed after WATCHER_SECONDS."""
        try:
            return abs(time.time() - (self.folder / "watcher.alive").stat().st_mtime) < WATCHER_SECONDS
        except OSError:
            return False

    def investigate(self, run: int, cases: list[str]) -> bool:
        """Asks the watcher to analyse tests of a retest. Once for each run, so False for every later press."""
        id = f"retest-{run}"
        target = self.folder / f"{id}.answer.json"
        if target.exists():
            return False
        self.store(target, {"id": id, "answer": "investigate", "run": run, "cases": cases, "time": datetime.now(UTC).isoformat(timespec="seconds")})
        return True

    def ask_stats(self, finding: str) -> None:
        """Asks the watcher for the statistics of a finding, or of the last analysis. Its answer has the same id."""
        id = f"stats-{uuid4().hex[:12]}"
        self.store(self.folder / f"{id}.answer.json",
                   {"id": id, "answer": "stats", "finding": finding, "time": datetime.now(UTC).isoformat(timespec="seconds")})  # fmt: skip

    def ask(self, question: str) -> None:
        """Passes a question for the knowledge base to the watcher."""
        id = f"ask-{uuid4().hex[:12]}"
        self.store(self.folder / f"{id}.answer.json",
                   {"id": id, "answer": "ask", "question": question, "time": datetime.now(UTC).isoformat(timespec="seconds")})  # fmt: skip

    def store(self, target: Path, content: dict) -> None:
        # Under another name first, so that the watcher never reads half a file.
        unfinished = target.with_name(f"{target.name}.tmp")
        unfinished.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
        unfinished.replace(target)
