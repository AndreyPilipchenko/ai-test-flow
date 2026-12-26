"""Shows waiting steps in Slack and passes the owner's answer to GitHub. Decides nothing itself.

GitHub keeps the state, so a restart loses nothing. Start: see README.md.
"""
import logging
import os
import threading
import time
from collections.abc import Callable

from slack_sdk.errors import SlackClientError

import messages
from github import GitHub, Refused, Unavailable, run_link

SECONDS_BETWEEN_POLLS = 15
log = logging.getLogger("approvals")
# SlackClientError is an answer that says no; OSError is no connection.
SLACK_ERRORS = (SlackClientError, OSError)


class Bot:
    def __init__(self, github: GitHub, slack, owner_id: str, channel: str, secrets: list[str]):
        self.github = github
        self.slack = slack
        self.owner_id = owner_id
        self.channel = channel
        self.secrets = secrets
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
                        self.post(f"The workflow ended with: {ended}. Details: {link}", thread_ts=message)
                        del self.following[step]
            except (Refused, Unavailable) as error:
                log.warning("%s", error)
            except SLACK_ERRORS as error:
                log.warning("Slack: %s", type(error).__name__)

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
            reason = "Slack did not take the complete message. Restart the bot to show it again"
        self.post("A waiting step cannot be approved here", blocks=messages.warning(repository, self.github.owner, run, reason))

    def press(self, body: dict, reply: Callable[[str], object]) -> None:
        """Handles Approve and Reject. The reply is visible only to the person who pressed."""
        if body["user"]["id"] != self.owner_id:
            reply("Only the owner may decide. Nothing was changed.")
            return
        action, message = body["actions"][0], body["message"]
        state = action["action_id"]
        repository, run, fingerprint = action["value"].split("/")
        step = (repository, int(run))
        with self.marking:
            if step in self.pressed or step in self.answered:
                reply("This request already has an answer, or it is being sent. This press changed nothing.")
                return
            self.pressed.add(step)
        try:
            self.close(message, f"You pressed {'Approve' if state == 'approved' else 'Reject'}. Waiting for GitHub to confirm.")
            self.send(step, state, fingerprint, message, reply)
        finally:
            self.pressed.discard(step)

    def send(self, step: tuple[str, int], state: str, fingerprint: str, message: dict, reply: Callable[[str], object]) -> None:
        with self.lock:
            try:
                request = self.github.load(*step)
                if request.fingerprint != fingerprint:
                    raise Refused("The text changed after this message was sent")
            except Unavailable as error:
                self.update(message, message["blocks"], "Waiting for your answer")
                reply(f"{error}. Nothing was sent. Press again later.")
                return
            except Refused as error:
                self.close(message, f"Nothing was approved. {error}.")
                return
            try:
                self.github.answer(request, state)
            except Unavailable as error:
                self.update(message, message["blocks"], "Waiting for your answer")
                reply(f"{error}, so the result is unknown. Look at {run_link(request.owner, *step)}")
                return
            except Refused as error:
                self.close(message, f"Nothing was approved. {error}.")
                return
            self.answered.add(step)
            if state == "approved":
                self.following[step] = message["ts"]
                self.close(message, "Approved. The workflow checks the text again and then does the work. Its result follows in the thread.")
            else:
                self.close(message, f"Rejected. {messages.REJECT[request.preview['kind']]}")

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
    bot = Bot(GitHub(env["APPROVAL_APP_ID"], env["APPROVAL_APP_PRIVATE_KEY"]), app.client, env["SLACK_OWNER_ID"], env["SLACK_CHANNEL_ID"], secrets)

    def handle(ack, body, respond):
        ack()
        bot.press(body, lambda text: respond(text, response_type="ephemeral", replace_original=False))

    app.action("approved")(handle)
    app.action("rejected")(handle)
    SocketModeHandler(app, env["SLACK_APP_TOKEN"]).connect()
    log.info("Connected to Slack")
    while True:
        bot.poll()
        time.sleep(SECONDS_BETWEEN_POLLS)


if __name__ == "__main__":
    main()
