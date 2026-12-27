"""Shows waiting steps in Slack and passes the owner's answer to GitHub. Decides nothing itself.

GitHub keeps the state, so a restart loses nothing. Start: see README.md.
"""
import logging
import os
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path

from slack_sdk.errors import SlackClientError

import messages
import texts
from github import REPOSITORIES, GitHub, Refused, Unavailable, retest_run, run_link
from inbox import Inbox

SECONDS_BETWEEN_POLLS = 15
log = logging.getLogger("approvals")
# SlackClientError is an answer that says no; OSError is no connection.
SLACK_ERRORS = (SlackClientError, OSError)


class Bot:
    def __init__(self, github: GitHub, slack, owner_id: str, channel: str, secrets: list[str], inbox: Inbox):
        self.github = github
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

    def post(self, text: str, **more) -> dict:
        return self.slack.chat_postMessage(channel=self.channel, text=text, unfurl_links=False, unfurl_media=False, **more)

    def poll(self) -> None:
        """Shows each new request once and reports finished ones. The next poll tries again what failed."""
        with self.lock:
            try:
                for step in self.github.waiting():
                    if step not in self.shown and step not in self.answered:
                        self.show(*step)
                        self.shown.add(step)
                for step, message in list(self.following.items()):
                    if ended := self.github.result(*step):
                        link = run_link(self.github.owner, *step)
                        self.post(texts.ENDED.format(result=ended, link=link), thread_ts=message)
                        del self.following[step]
            except (Refused, Unavailable) as error:
                log.warning("%s", error)
            except SLACK_ERRORS as error:
                log.warning("Slack: %s", type(error).__name__)
            # On its own, so that neither side waits for the other's errors.
            try:
                for path in self.inbox.new():
                    if path.name not in self.shown_files:
                        self.show_local(path)
                        self.shown_files.add(path.name)
                        self.inbox.mark_shown(path)
            except (Refused, Unavailable) as error:
                log.warning("%s", error)
            except SLACK_ERRORS as error:
                log.warning("A message of the watcher was not shown or marked: %s", type(error).__name__)

    def show_local(self, path: Path) -> None:
        """A message of the watcher, or only the name of a file that does not fit."""
        # Makes sure that the owner's name for the links is known.
        self.github.installation_token()
        try:
            message = self.inbox.load(path)
            for blocks in messages.local(message, run_link(self.github.owner, REPOSITORIES[1], message.run), self.secrets):
                title = texts.LOCAL_TITLES[message.kind].format(run=message.run, finding=message.finding)
                if message.kind == "stats":
                    self.slack.chat_postEphemeral(channel=self.channel, user=self.owner_id, text=title, blocks=blocks)
                else:
                    self.post(title, blocks=blocks)
            return
        except Refused as error:
            reason = str(error)
        except SLACK_ERRORS as error:
            log.warning("Slack did not take a message of the watcher: %s", type(error).__name__)
            reason = texts.SLACK_REFUSED_LOCAL
        self.post(texts.CANNOT_SHOW, blocks=[messages.header(texts.CANNOT_SHOW), *messages.plain(f"{path.name[:200]}\n{reason}")])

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
            self.close(message, texts.STORED.format(button=texts.BUTTONS[action["action_id"]]))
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

    def show(self, repository: str, run: int) -> None:
        try:
            request = self.github.load(repository, run)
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
        """Handles Approve and Reject. The reply is visible only to the person who pressed."""
        if body["user"]["id"] != self.owner_id:
            reply(texts.ONLY_OWNER)
            return
        action, message = body["actions"][0], body["message"]
        state = action["action_id"]
        repository, run, fingerprint = action["value"].split("/")
        step = (repository, int(run))
        with self.marking:
            if step in self.pressed or step in self.answered:
                reply(texts.ANSWERED)
                return
            self.pressed.add(step)
        try:
            self.close(message, texts.PRESSED.format(button=texts.BUTTONS[state]))
            self.send(step, state, fingerprint, message, reply)
        finally:
            self.pressed.discard(step)

    def send(self, step: tuple[str, int], state: str, fingerprint: str, message: dict, reply: Callable[[str], object]) -> None:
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
                self.close(message, texts.NOT_APPROVED.format(reason=error))
                return
            try:
                self.github.answer(request, state)
            except Unavailable as error:
                self.update(message, message["blocks"], texts.WAITING)
                reply(texts.UNKNOWN_RESULT.format(reason=error, link=run_link(request.owner, *step)))
                return
            except Refused as error:
                self.close(message, texts.NOT_APPROVED.format(reason=error))
                return
            self.answered.add(step)
            if state == "approved":
                self.following[step] = message["ts"]
                self.close(message, texts.APPROVED)
            else:
                self.close(message, texts.REJECTED.format(result=texts.REJECT[request.preview["kind"]]))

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
                    self.update(message, messages.investigating(message["blocks"]), texts.INVESTIGATING)
                else:
                    reply(texts.INVESTIGATED)

    def close(self, message: dict, outcome: str) -> None:
        self.update(message, messages.decided(message["blocks"], outcome), outcome)

    def update(self, message: dict, blocks: list[dict], text: str) -> None:
        """Only changes what is shown, so a failure must not stop the answer."""
        try:
            self.slack.chat_update(channel=self.channel, ts=message["ts"], text=text, blocks=blocks)
        except SLACK_ERRORS as error:
            log.warning("Slack did not update a message: %s", type(error).__name__)


def main() -> None:
    from slack_bolt import App
    from slack_bolt.adapter.socket_mode import SocketModeHandler

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    env = os.environ
    app = App(token=env["SLACK_BOT_TOKEN"])
    secrets = [env[name] for name in ("SLACK_APP_TOKEN", "SLACK_BOT_TOKEN", "APPROVAL_APP_PRIVATE_KEY")]
    bot = Bot(GitHub(env["APPROVAL_APP_ID"], env["APPROVAL_APP_PRIVATE_KEY"]), app.client, env["SLACK_OWNER_ID"], env["SLACK_CHANNEL_ID"], secrets,
              Inbox(Path("/inbox")))

    def handle(ack, body, respond):
        ack()
        bot.press(body, lambda text: respond(text, response_type="ephemeral", replace_original=False))

    def handle_local(ack, body, respond):
        ack()
        bot.answer(body, lambda text: respond(text, response_type="ephemeral", replace_original=False))

    def handle_investigate(ack, body, respond):
        ack()
        bot.investigate(body, lambda text: respond(text, response_type="ephemeral", replace_original=False))

    def handle_stats(ack, body, respond):
        ack()
        bot.stats(body, lambda text: respond(text, response_type="ephemeral"))

    app.command("/stats")(handle_stats)
    app.action(messages.INVESTIGATE)(handle_investigate)
    for name in ("investigate", "continue", "keep-private"):
        app.action(name)(handle_local)
    app.action("approved")(handle)
    app.action("rejected")(handle)
    SocketModeHandler(app, env["SLACK_APP_TOKEN"]).connect()
    log.info("Connected to Slack")
    while True:
        bot.poll()
        time.sleep(SECONDS_BETWEEN_POLLS)


if __name__ == "__main__":
    main()
