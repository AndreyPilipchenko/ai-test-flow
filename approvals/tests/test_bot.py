import json
import threading
import unittest
from pathlib import Path

from slack_sdk.errors import SlackApiError

import bot
from inbox import Inbox
from tests.samples import OWNER, FakeServer, connect

SLACK_OWNER = "U0OWNER"


class FakeSlack:
    def __init__(self):
        self.posts = []
        self.updates = []
        self.windows = []
        self.refuse = lambda message: False

    def chat_postMessage(self, **message):
        if self.refuse(message):
            raise SlackApiError("refused", {"error": "msg_too_long"})
        self.posts.append(message)
        return {"ts": str(len(self.posts))}

    def chat_postEphemeral(self, user, **message):
        """Visible only to this user."""
        self.chat_postMessage(only=user, **message)

    def views_open(self, trigger_id, view):
        if self.refuse(view):
            raise SlackApiError("refused", {"error": "expired_trigger_id"})
        self.windows.append(view)

    def chat_update(self, **message):
        if self.refuse(message):
            raise SlackApiError("refused", {"error": "ratelimited"})
        self.updates.append(message)


class Presses(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer()
        self.slack = FakeSlack()
        self.replies = []
        self.bot = self.start()

    def start(self) -> bot.Bot:
        return bot.Bot(connect(self.server), self.slack, SLACK_OWNER, "C1", [], Inbox(Path("no-folder")), 3)

    def buttons(self, index=-1) -> list[dict]:
        return [item for block in self.slack.posts[index].get("blocks", []) if block["type"] == "actions" for item in block["elements"]]

    def press(self, name="approved", user=SLACK_OWNER, index=0, on=None, **more):
        """What Slack sends for a button of a message that the bot posted."""
        button = next(item for item in self.buttons(index) if item["action_id"] == name)
        body = {"user": {"id": user, **more}, "channel": {"id": "C1"}, "actions": [button],
                "message": {"ts": str(index + 1), "blocks": self.slack.posts[index]["blocks"]}}
        (on or self.bot).press(body, self.replies.append)

    def shown(self) -> str:
        return json.dumps(self.slack.updates[-1])

    def test_asks_once_and_approves(self):
        self.server.add(1)
        self.bot.poll()
        self.bot.poll()
        self.assertEqual(len(self.slack.posts), 1)
        self.press()
        self.assertEqual([(run, body["state"]) for run, body in self.server.answers], [(1, "approved")])
        self.assertIn("Approved", self.shown())
        self.assertNotIn('"actions"', self.shown())

    def test_rejects(self):
        self.server.add(1)
        self.bot.poll()
        self.press("rejected")
        self.assertEqual(self.server.answers[0][1]["state"], "rejected")
        self.assertIn("Rejected. No bug is filed", self.shown())

    def test_shows_how_the_approved_run_ended(self):
        for conclusion in ("success", "failure"):
            self.server.add(1)
            self.bot = self.start()
            self.slack.posts.clear()
            self.bot.poll()
            self.press()
            self.bot.poll()
            self.assertEqual(len(self.slack.posts), 1)
            self.server.finish(1, conclusion)
            self.bot.poll()
            self.bot.poll()
            self.assertEqual(len(self.slack.posts), 2)
            self.assertEqual(self.slack.posts[1]["thread_ts"], "1")
            self.assertIn(conclusion, self.slack.posts[1]["text"])

    def test_the_buttons_disappear_before_github_is_asked(self):
        for name, label in (("approved", "Approve"), ("rejected", "Reject")):
            with self.subTest(name):
                self.server.add(1)
                self.bot, self.slack = self.start(), FakeSlack()
                self.bot.slack = self.slack
                self.bot.poll()
                seen, send = [], self.bot.github.send
                self.bot.github.send = lambda *call: (seen.append(self.shown()), send(*call))[1]
                self.press(name)
                self.assertIn(f"You pressed {label}", seen[0])
                self.assertNotIn('"actions"', seen[0])
                self.assertNotIn("You pressed", self.shown())

    def test_the_buttons_disappear_while_the_bot_is_busy(self):
        self.server.add(1)
        self.bot.poll()
        with self.bot.lock:
            first = threading.Thread(target=self.press)
            first.start()
            for _ in range(500):
                if self.slack.updates:
                    break
                first.join(0.01)
            self.assertNotIn('"actions"', self.shown())
            self.press("rejected")
            self.assertIn("already", self.replies[-1])
        first.join()
        self.assertEqual([body["state"] for _, body in self.server.answers], ["approved"])

    def test_slack_refusing_an_update_does_not_stop_the_answer(self):
        self.server.add(1)
        self.bot.poll()
        self.slack.refuse = lambda message: True
        self.press()
        self.assertEqual(len(self.server.answers), 1)

    def test_another_user_changes_nothing(self):
        self.server.add(1)
        self.bot.poll()
        self.press(user="U0OTHER")
        self.press(user="U0OTHER", name="rejected")
        # The same name does not help, only the ID counts.
        self.press(user="U0OTHER", username=OWNER, name="approved")
        self.assertEqual((self.server.answers, self.slack.updates), ([], []))
        self.assertEqual(len(self.replies), 3)
        self.assertIn("Only the owner", self.replies[0])
        self.press()
        self.assertEqual(len(self.server.answers), 1)

    def test_only_the_first_press_counts(self):
        for first, second in (("approved", "approved"), ("approved", "rejected"), ("rejected", "approved")):
            with self.subTest(first=first, second=second):
                self.server.add(1)
                self.server.answers.clear()
                self.slack.posts.clear()
                self.bot = self.start()
                self.bot.poll()
                self.press(first)
                # GitHub may still list the run as waiting for a moment.
                self.server.runs[1]["run"]["status"] = "waiting"
                self.press(second)
                self.assertEqual([body["state"] for _, body in self.server.answers], [first])

    def test_a_changed_text_is_not_approved(self):
        self.server.add(1)
        self.bot.poll()
        self.server.add(1, preview={"text": "Something else"})
        self.press()
        self.assertEqual(self.server.answers, [])
        self.assertIn("changed", self.shown())

    def test_an_old_message_says_that_nothing_waits(self):
        self.server.add(1)
        self.bot.poll()
        self.server.finish(1, "cancelled")
        self.press()
        self.assertEqual(self.server.answers, [])
        self.assertIn("no longer waits", self.shown())

    def test_after_a_restart(self):
        self.server.add(1)
        self.server.add(2)
        self.bot.poll()
        self.press(index=0)
        restarted = self.start()
        restarted.poll()
        # Only the undecided request is shown again; its old message still works, once.
        self.assertEqual(len(self.slack.posts), 3)
        self.press(index=1, on=restarted)
        self.press(index=2, on=restarted)
        self.assertEqual([run for run, _ in self.server.answers], [1, 2])

    def test_never_claims_an_approval_without_an_answer(self):
        self.server.add(1)
        self.bot.poll()
        self.server.answer_status = 502
        self.press()
        self.assertIn("unknown", self.replies[-1])
        # The buttons are back, without a claim.
        self.assertEqual(self.slack.updates[-1]["blocks"], self.slack.posts[0]["blocks"])
        self.server.answer_status = 403
        self.press()
        self.assertNotIn("Approved", self.shown())
        self.assertIn("refused", self.shown())

    def test_no_connection_before_the_answer(self):
        self.server.add(1)
        self.bot.poll()
        self.server.down = True
        self.press()
        self.assertIn("Nothing was sent", self.replies[-1])
        self.assertEqual(self.slack.updates[-1]["blocks"], self.slack.posts[0]["blocks"])
        self.server.down = False
        self.press()
        self.assertEqual(len(self.server.answers), 1)

    def test_an_unknown_step_gets_one_warning_without_buttons(self):
        self.server.add(1, path=".github/workflows/other.yml")
        self.server.add(2, preview={"text": "password: hunter2hunter2"})
        self.bot.poll()
        self.bot.poll()
        self.assertEqual(len(self.slack.posts), 2)
        self.assertEqual([self.buttons(0), self.buttons(1)], [[], []])
        self.assertNotIn("hunter2", json.dumps(self.slack.posts))
        self.assertEqual(self.server.answers, [])

    def test_github_down_is_tried_again(self):
        self.server.add(1)
        self.server.down = True
        self.bot.poll()
        self.assertEqual(self.slack.posts, [])
        self.server.down = False
        self.bot.poll()
        self.assertEqual(len(self.slack.posts), 1)

    def test_a_message_that_slack_refuses_leaves_a_warning(self):
        self.server.add(1)
        self.slack.refuse = lambda message: any(block["type"] == "actions" for block in message["blocks"])
        self.bot.poll()
        self.bot.poll()
        self.assertEqual(len(self.slack.posts), 1)
        self.assertEqual(self.buttons(0), [])

    def test_slack_down_is_tried_again(self):
        self.server.add(1)
        self.slack.refuse = lambda message: True
        self.bot.poll()
        self.slack.refuse = lambda message: False
        self.bot.poll()
        self.assertEqual(len(self.buttons(0)), 3)


if __name__ == "__main__":
    unittest.main()
