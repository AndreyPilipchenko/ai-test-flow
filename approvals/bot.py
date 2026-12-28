"""Shows waiting steps in Slack and passes the owner's answer to GitHub. Decides nothing itself.

GitHub keeps the state, so a restart loses nothing. Start: see README.md.
"""
import logging
import os
import re
import threading
import time
import tomllib
from collections.abc import Callable
from pathlib import Path

from slack_sdk.errors import SlackClientError

import messages
import texts
from github import REPOSITORIES, GitHub, Refused, Request, Unavailable, retest_run, run_link
from inbox import BUTTONS, CHANGES, RERUN_KINDS, Inbox, Message

SECONDS_BETWEEN_POLLS = 15
# GitHub needs a moment after a failed run until its rerun waits.
SECONDS_FOR_RERUN = 120
# The same limit as in agents/knowledge/ask.py.
MAX_QUESTION = 1_000
log = logging.getLogger("approvals")
# SlackClientError is an answer that says no; OSError is no connection.
SLACK_ERRORS = (SlackClientError, OSError)


class Bot:
    def __init__(self, github: GitHub, slack, owner_id: str, channel: str, secrets: list[str], inbox: Inbox, most_changes: int):
        self.github = github
        self.most_changes = most_changes
        self.slack = slack
        self.owner_id = owner_id
        self.channel = channel
        self.secrets = secrets
        self.inbox = inbox
        self.shown_files: set[str] = set()
        # One press or poll at a time, so that the first press counts.
        self.lock = threading.Lock()
        self.shown: set[tuple[str, int]] = set()
        self.answered: set[tuple[str, int]] = set()
        # Has its own lock, because a poll can hold the other one for seconds.
        self.marking = threading.Lock()
        self.pressed: set[tuple[str, int]] = set()
        # shortcut: lost at a restart, then only GitHub shows how an approved run ended
        self.following: dict[tuple[str, int], str] = {}
        # Reruns have no message of their own. The watcher's message about the failed run offers them.
        self.waiting: list[tuple[str, int]] = []
        self.reruns: dict[tuple[str, int], Request] = {}
        # Messages whose window of Request changes was opened. Slack does not send the message again with the note.
        self.windows: dict[str, tuple[str, dict]] = {}

    def post(self, text: str, **more) -> dict:
        return self.slack.chat_postMessage(channel=self.channel, text=text, unfurl_links=False, unfurl_media=False, **more)

    def poll(self) -> None:
        """Shows each new request once and reports finished ones. The next poll tries again what failed."""
        with self.lock:
            try:
                self.waiting = self.github.waiting()
                for step in self.waiting:
                    if step not in self.shown and step not in self.answered:
                        self.show(*step)
                        self.shown.add(step)
                for step, message in list(self.following.items()):
                    if ended := self.github.result(*step):
                        link = run_link(self.github.owner, *step)
                        text = texts.ENDED if step not in self.reruns else texts.RERUN_PASSED if ended == "success" else texts.RERUN_ENDED
                        self.post(text.format(result=ended, link=link), thread_ts=message)
                        del self.following[step]
            except (Refused, Unavailable) as error:
                log.warning("%s", error)
            except SLACK_ERRORS as error:
                log.warning("Slack: %s", type(error).__name__)
            # On its own, so that neither side waits for the other's errors.
            try:
                for path in self.inbox.new():
                    if path.name not in self.shown_files and self.show_local(path):
                        self.shown_files.add(path.name)
                        self.inbox.mark_shown(path)
            except (Refused, Unavailable) as error:
                log.warning("%s", error)
            except SLACK_ERRORS as error:
                log.warning("A message of the watcher was not shown or marked: %s", type(error).__name__)

    def rerun_of(self, message: Message) -> Request | None:
        """The step that waits to repeat the failed run of this message."""
        if message.kind not in RERUN_KINDS:
            return None
        return next((request for step, request in self.reruns.items()
                     if step in self.waiting and step not in self.answered and int(request.preview["source"]) == message.run), None)  # fmt: skip

    def show_local(self, path: Path) -> bool:
        """A message of the watcher, or only the name of a file that does not fit. False if it still waits for its rerun."""
        # Makes sure that the owner's name for the links is known.
        self.github.installation_token()
        try:
            message = self.inbox.load(path)
            rerun = self.rerun_of(message)
            # An analysis takes longer than that anyway.
            if not rerun and message.kind in ("alert", "question") and time.time() - path.stat().st_mtime < SECONDS_FOR_RERUN:
                return False
            for blocks in messages.local(message, run_link(self.github.owner, REPOSITORIES[1], message.run), self.secrets, rerun, self.github.owner):
                title = texts.LOCAL_TITLES[message.kind].format(run=message.run, finding=message.finding)
                if message.kind == "stats":
                    self.slack.chat_postEphemeral(channel=self.channel, user=self.owner_id, text=title, blocks=blocks)
                else:
                    self.post(title, blocks=blocks)
            return True
        except Refused as error:
            reason = str(error)
        except SLACK_ERRORS as error:
            log.warning("Slack did not take a message of the watcher: %s", type(error).__name__)
            reason = texts.SLACK_REFUSED_LOCAL
        self.post(texts.CANNOT_SHOW, blocks=[messages.header(texts.CANNOT_SHOW), *messages.plain(f"{path.name[:200]}\n{reason}")])
        return True

    def answer(self, body: dict, reply: Callable[[str], object]) -> None:
        """Stores an answer for the watcher. It approves nothing."""
        if body["user"]["id"] != self.owner_id:
            reply(texts.ONLY_OWNER)
            return
        action, message = body["actions"][0], body["message"]
        # Not the lock of a poll, so that a press never waits for GitHub.
        with self.marking:
            try:
                stored = self.inbox.answer(action["action_id"], action["value"])
            except Refused as error:
                self.close(message, texts.NOT_STORED.format(reason=error))
                return
            except OSError as error:
                log.warning("An answer was not stored: %s", type(error).__name__)
                reply(texts.STORE_FAILED)
                return
        if stored:
            outcome = texts.COUNTED if action["action_id"] in BUTTONS["answer"] else texts.STORED
            self.close(message, outcome.format(button=texts.BUTTONS[action["action_id"]]))
        else:
            reply(texts.ANSWERED)

    def stats(self, body: dict, reply: Callable[[str], object]) -> None:
        """Passes the question of /stats to the watcher. The bot never sees the stored analyses."""
        finding = (body.get("text") or "").strip().upper()
        if body["user_id"] != self.owner_id:
            reply(texts.STATS_ONLY_OWNER)
        elif not re.fullmatch(r"(F-\d{3,9})?", finding, re.ASCII):
            reply(texts.STATS_USAGE)
        elif not self.inbox.watched():
            reply(texts.STATS_WATCHER_OFF)
        else:
            try:
                self.inbox.ask_stats(finding)
            except OSError as error:
                log.warning("A question was not stored: %s", type(error).__name__)
                reply(texts.STATS_FAILED)
                return
            reply(texts.STATS_ASKED)

    def ask(self, body: dict, reply: Callable[[str], object]) -> None:
        """Passes the question of /ask to the watcher. The bot uses no AI and never sees the files."""
        question = (body.get("text") or "").strip()
        if body["user_id"] != self.owner_id:
            reply(texts.ASK_ONLY_OWNER)
        elif not question:
            reply(texts.ASK_USAGE)
        elif len(question) > MAX_QUESTION:
            reply(texts.ASK_TOO_LONG.format(number=len(question)))
        elif not self.inbox.watched():
            reply(texts.ASK_WATCHER_OFF)
        else:
            try:
                messages.check_secrets(question, self.secrets, messages.REAL_SECRETS)
                self.inbox.ask(question)
            except Refused:
                reply(texts.ASK_SECRET)
                return
            except OSError as error:
                log.warning("A question was not stored: %s", type(error).__name__)
                reply(texts.STATS_FAILED)
                return
            reply(texts.ASK_ASKED)

    def show(self, repository: str, run: int) -> None:
        try:
            request = self.github.load(repository, run)
            if request.preview["kind"] == messages.RERUN:
                self.reruns[repository, run] = request
                return
            for blocks in messages.approval(request, self.secrets):
                self.post(messages.heading(request), blocks=blocks)
            return
        except Refused as error:
            reason = str(error)
        except SLACK_ERRORS as error:
            log.warning("Slack did not take a request: %s", type(error).__name__)
            reason = texts.SLACK_REFUSED
        self.post(texts.CANNOT_APPROVE, blocks=messages.warning(repository, self.github.owner, run, reason))

    def press(self, body: dict, reply: Callable[[str], object]) -> None:
        """Handles Approve, Reject and Rerun. The reply is visible only to the person who pressed."""
        if body["user"]["id"] != self.owner_id:
            reply(texts.ONLY_OWNER)
            return
        action, message = body["actions"][0], body["message"]
        name = action["action_id"]
        repository, run, fingerprint = action["value"].split("/")
        self.take((repository, int(run)), name, fingerprint, message, reply)

    def take(self, step: tuple[str, int], name: str, fingerprint: str, message: dict, reply: Callable[[str], object]) -> bool:
        """Lets in one press for each step, and says whether GitHub confirmed the answer."""
        with self.marking:
            if step in self.pressed or step in self.answered:
                reply(texts.ANSWERED)
                return False
            self.pressed.add(step)
        try:
            self.close(message, texts.PRESSED.format(button=texts.BUTTONS[name]), name)
            self.send(step, name, fingerprint, message, reply)
            return step in self.answered
        finally:
            self.pressed.discard(step)

    def send(self, step: tuple[str, int], name: str, fingerprint: str, message: dict, reply: Callable[[str], object]) -> None:
        approves = name in ("approved", messages.RERUN)
        refused = texts.NOT_REPEATED if name == messages.RERUN else texts.NOT_APPROVED
        with self.lock:
            try:
                request = self.github.load(*step)
                if request.fingerprint != fingerprint:
                    raise Refused(texts.TEXT_CHANGED)
            except Unavailable as error:
                self.update(message, message["blocks"], texts.WAITING)
                reply(texts.NOTHING_SENT.format(reason=error))
                return
            except Refused as error:
                self.close(message, refused.format(reason=error), name)
                return
            try:
                self.github.answer(request, "approved" if approves else "rejected")
            except Unavailable as error:
                self.update(message, message["blocks"], texts.WAITING)
                reply(texts.UNKNOWN_RESULT.format(reason=error, link=run_link(request.owner, *step)))
                return
            except Refused as error:
                self.close(message, refused.format(reason=error), name)
                return
            self.answered.add(step)
            if name == messages.RERUN:
                self.reruns[step] = request
            if approves:
                self.following[step] = message["ts"]
                self.close(message, texts.RERUN_APPROVED if name == messages.RERUN else texts.APPROVED, name)
            else:
                self.close(message, texts.REJECTED.format(result=texts.REJECT[request.preview["kind"]]))

    def not_changeable(self, value: str) -> str:
        """Why changes cannot be requested now, or nothing. Asks only this computer, because Slack waits 3 seconds."""
        try:
            if value.count("/") == 1:
                finding = self.inbox.finding(value)
            else:
                repository, run, _, finding = value.split("/")
                if (repository, int(run)) in self.pressed | self.answered:
                    finding = ""
            if not finding:
                return texts.ANSWERED
            most = self.most_changes
            return texts.CHANGES_USED.format(finding=finding, number=f"{most} request{'' if most == 1 else 's'}") if self.inbox.changes(finding) >= most else ""
        except Refused as error:
            return texts.NOT_STORED.format(reason=error)

    def open_window(self, body: dict, reply: Callable[[str], object]) -> None:
        """Request changes: asks for a choice and a note. Nothing changes until Send."""
        if body["user"]["id"] != self.owner_id:
            reply(texts.ONLY_OWNER)
            return
        value, message = body["actions"][0]["value"], body["message"]
        if reason := self.not_changeable(value):
            reply(reason)
            return
        self.windows[message["ts"]] = (value, message)
        try:
            self.slack.views_open(trigger_id=body["trigger_id"], view=messages.window(message["ts"]))
        except SLACK_ERRORS as error:
            log.warning("Slack did not open a window: %s", type(error).__name__)
            reply(texts.WINDOW_FAILED)

    def change(self, body: dict, ack: Callable[..., object]) -> None:
        """Send in the window. An error keeps it open, so that the note is not lost."""
        def refuse(reason: str, field: str = "note") -> None:
            ack(response_action="errors", errors={field: reason})

        values, key = body["view"]["state"]["values"], body["view"]["private_metadata"]
        name = (values["choice"]["choice"]["selected_option"] or {}).get("value")
        note = values["note"]["note"]["value"] or ""
        if body["user"]["id"] != self.owner_id:
            return refuse(texts.ONLY_OWNER)
        if name not in CHANGES:
            return refuse(texts.CHOICE_MISSING, "choice")
        if not note.strip():
            return refuse(texts.NOTE_MISSING)
        if len(note) > messages.MAX_NOTE:
            return refuse(texts.NOTE_TOO_LONG.format(number=len(note)))
        try:
            messages.check_secrets(note, self.secrets)
        except Refused:
            return refuse(texts.NOTE_SECRET)
        if key not in self.windows:
            return refuse(texts.WINDOW_OLD)
        value, message = self.windows[key]
        stored = texts.STORED.format(button=texts.BUTTONS[name])
        with self.marking:
            if reason := self.not_changeable(value):
                return refuse(reason)
            if value.count("/") == 1:
                try:
                    self.inbox.answer(name, value, note)
                except OSError as error:
                    log.warning("A note was not stored: %s", type(error).__name__)
                    return refuse(texts.STORE_FAILED)
        ack()
        if value.count("/") == 1:
            self.close(message, stored)
            return
        repository, run, fingerprint, finding = value.split("/")
        reasons: list[str] = []
        # Rejected first, so that the old text can no longer be approved (FR-038).
        if self.take((repository, int(run)), messages.CHANGE, fingerprint, message, reasons.append):
            try:
                self.inbox.change(name, finding, int(run), fingerprint, note)
                self.close(message, texts.REJECTED_FOR_CHANGES.format(stored=stored))
                return
            except OSError as error:
                log.warning("A note was not stored: %s", type(error).__name__)
                self.close(message, texts.REJECTED_FOR_CHANGES.format(stored=texts.NOTE_LOST))
        text = "\n".join([*reasons, texts.NOTE_NOT_PASSED])
        try:
            self.slack.chat_postEphemeral(channel=self.channel, user=self.owner_id, text=text, blocks=messages.plain(f"{text}\n\n{note}"))
        except SLACK_ERRORS as error:
            log.warning("Slack did not take a note back: %s", type(error).__name__)

    def investigate(self, body: dict, reply: Callable[[str], object]) -> None:
        """Asks the watcher to analyse the other failures of a retest. The request itself keeps waiting."""
        if body["user"]["id"] != self.owner_id:
            reply(texts.ONLY_OWNER)
            return
        repository, run, fingerprint = body["actions"][0]["value"].split("/")
        step, message = (repository, int(run)), body["message"]
        with self.lock:
            try:
                request = self.github.load(*step)
                if request.fingerprint != fingerprint:
                    raise Refused(texts.TEXT_CHANGED)
            except (Refused, Unavailable) as error:
                reply(texts.NOT_STORED.format(reason=error))
                return
            # Together with the update, so that it cannot bring back the buttons after Approve or Reject.
            with self.marking:
                if step in self.pressed or step in self.answered:
                    reply(texts.ANSWERED)
                    return
                if not self.inbox.watched():
                    reply(texts.WATCHER_OFF)
                    return
                try:
                    stored = self.inbox.investigate(retest_run(request.preview), request.preview["investigate"])
                except OSError as error:
                    log.warning("An answer was not stored: %s", type(error).__name__)
                    reply(texts.STORE_FAILED)
                    return
                if stored:
                    self.update(message, messages.without(message["blocks"], messages.INVESTIGATE, texts.INVESTIGATING), texts.INVESTIGATING)
                else:
                    reply(texts.INVESTIGATED)

    def close(self, message: dict, outcome: str, name: str = "") -> None:
        """Shows the outcome in place of the buttons. Rerun leaves the watcher's buttons, which ask something else."""
        blocks = messages.without(message["blocks"], name, outcome) if name == messages.RERUN else messages.decided(message["blocks"], outcome)
        self.update(message, blocks, outcome)

    def update(self, message: dict, blocks: list[dict], text: str) -> None:
        """Only changes what is shown, so a failure must not stop the answer."""
        try:
            self.slack.chat_update(channel=self.channel, ts=message["ts"], text=text, blocks=blocks)
        except SLACK_ERRORS as error:
            log.warning("Slack did not update a message: %s", type(error).__name__)


def most_changes(file: Path) -> int:
    """New versions for each finding. The watcher checks the whole file, and this number again."""
    try:
        number = tomllib.loads(file.read_text(encoding="utf-8"))["root-cause"]["new_versions"]
    except (OSError, ValueError, KeyError, TypeError):
        number = None
    if type(number) is not int or number < 1:
        raise SystemExit("Refused: agents/config.toml has no valid new_versions")
    return number


def main() -> None:
    from slack_bolt import App
    from slack_bolt.adapter.socket_mode import SocketModeHandler

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    env = os.environ
    app = App(token=env["SLACK_BOT_TOKEN"])
    secrets = [env[name] for name in ("SLACK_APP_TOKEN", "SLACK_BOT_TOKEN", "APPROVAL_APP_PRIVATE_KEY")]
    bot = Bot(GitHub(env["APPROVAL_APP_ID"], env["APPROVAL_APP_PRIVATE_KEY"]), app.client, env["SLACK_OWNER_ID"], env["SLACK_CHANNEL_ID"], secrets,
              Inbox(Path("/inbox")), most_changes(Path("/config.toml")))

    def handle(ack, body, respond):
        ack()
        bot.press(body, lambda text: respond(text, response_type="ephemeral", replace_original=False))

    def handle_local(ack, body, respond):
        ack()
        bot.answer(body, lambda text: respond(text, response_type="ephemeral", replace_original=False))

    def handle_investigate(ack, body, respond):
        ack()
        bot.investigate(body, lambda text: respond(text, response_type="ephemeral", replace_original=False))

    def handle_window(ack, body, respond):
        ack()
        bot.open_window(body, lambda text: respond(text, response_type="ephemeral", replace_original=False))

    def handle_change(ack, body):
        bot.change(body, ack)

    def handle_stats(ack, body, respond):
        ack()
        bot.stats(body, lambda text: respond(text, response_type="ephemeral"))

    def handle_ask(ack, body, respond):
        ack()
        bot.ask(body, lambda text: respond(text, response_type="ephemeral"))

    app.command("/stats")(handle_stats)
    app.command("/ask")(handle_ask)
    app.action(messages.INVESTIGATE)(handle_investigate)
    for name in ("investigate", "continue", "keep-private", *BUTTONS["answer"]):
        app.action(name)(handle_local)
    app.action("approved")(handle)
    app.action("rejected")(handle)
    app.action(messages.RERUN)(handle)
    app.action(messages.CHANGE)(handle_window)
    app.view(messages.CHANGE)(handle_change)
    SocketModeHandler(app, env["SLACK_APP_TOKEN"]).connect()
    log.info("Connected to Slack")
    while True:
        bot.poll()
        time.sleep(SECONDS_BETWEEN_POLLS)


if __name__ == "__main__":
    main()
