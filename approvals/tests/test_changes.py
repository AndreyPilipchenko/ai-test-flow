"""Request changes: the button, its window, and what the watcher gets (FR-036 to FR-038, FR-041)."""
import json
import os
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

import bot
import messages
from inbox import Inbox
from tests.samples import CLOSE, FakeServer, connect
from tests.test_bot import SLACK_OWNER, FakeSlack

SECRET = "planted-Value-4711"
PRINT = "f" * 64
NOTE = "Name the sender.\n\n  <!channel> & *not bold*"


class RequestChanges(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.server, self.slack, self.replies = FakeServer(), FakeSlack(), []
        self.bot = self.start()

    def start(self) -> bot.Bot:
        return bot.Bot(connect(self.server), self.slack, SLACK_OWNER, "C1", [SECRET], Inbox(self.folder), 3)

    def analysis(self, id="200-a"):
        path = self.folder / f"{id}.json"
        path.write_text(json.dumps({"id": id, "kind": "analysis", "run": 200, "text": "Product defect", "finding": "F-003", "fingerprint": PRINT}), encoding="utf-8")
        os.utime(path, (time.time() - 600, time.time() - 600))
        self.bot.poll()

    def request(self, run=1, **preview):
        self.server.add(run, preview={"source": "F-003", **preview})
        self.bot.poll()

    def names(self, blocks=None) -> list[str]:
        blocks = self.slack.posts[-1]["blocks"] if blocks is None else blocks
        return [item["action_id"] for block in blocks if block["type"] == "actions" for item in block["elements"]]

    def body(self, name=messages.CHANGE, user=SLACK_OWNER) -> dict:
        blocks = self.slack.posts[-1]["blocks"]
        button = next(item for block in blocks if block["type"] == "actions" for item in block["elements"] if item["action_id"] == name)
        return {"user": {"id": user}, "trigger_id": "T1", "actions": [button], "message": {"ts": "7", "blocks": blocks}}

    def press(self, on=None, **more):
        (on or self.bot).open_window(self.body(**more), self.replies.append)

    def send(self, choice="change-text", note=NOTE, user=SLACK_OWNER, on=None) -> dict:
        """Presses Send. Returns the errors that the window shows, or nothing if it closed."""
        view = {**self.slack.windows[-1], "state": {"values": {
            "choice": {"choice": {"selected_option": {"value": choice} if choice else None}}, "note": {"note": {"value": note}}}}}
        answers = []
        (on or self.bot).change({"user": {"id": user}, "view": view}, lambda **answer: answers.append(answer))
        self.assertEqual(len(answers), 1)
        return answers[0].get("errors", {})

    def answers(self) -> list[dict]:
        return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(self.folder.glob("*.answer.json"))]

    def shown(self) -> str:
        return json.dumps(self.slack.updates[-1])

    def test_offered_only_where_the_spec_says_so(self):
        self.analysis()
        self.assertEqual(self.names(), ["continue", messages.CHANGE, "keep-private"])
        for run, (kind, offered) in enumerate((("file-bug", True), ("create-task", True), ("close-bug", False)), 1):
            with self.subTest(kind):
                self.request(run, **(CLOSE if kind == "close-bug" else {"kind": kind}))
                self.assertEqual(messages.CHANGE in self.names(), offered)

    def test_the_window_offers_both_choices_and_names_no_amount(self):
        self.analysis()
        self.press()
        window, = self.slack.windows
        shown = json.dumps(window)
        for text in ("Change the text", "Analyse again", "draws additional cost", "2,000"):
            self.assertIn(text, shown)
        self.assertNotRegex(shown, r"\$|dollar")
        # Slack refuses a longer text.
        for choice in window["blocks"][1]["element"]["options"]:
            self.assertLessEqual(max(len(choice["text"]["text"]), len(choice["description"]["text"])), 75)
        self.assertEqual(window["blocks"][-1]["element"]["max_length"], 2000)
        # Closing it sends nothing, so nothing has changed.
        self.assertEqual((self.answers(), self.slack.updates, self.server.answers), ([], [], []))

    def test_an_analysis_passes_choice_and_note_to_the_watcher(self):
        self.analysis()
        self.press()
        self.assertEqual(self.send("analyse-again"), {})
        answer, = self.answers()
        self.assertEqual({**answer, "time": ""}, {"id": "200-a", "answer": "analyse-again", "finding": "F-003", "note": NOTE, "fingerprint": PRINT, "time": ""})
        self.assertIn("Analyse again", self.shown())
        self.assertEqual(self.names(self.slack.updates[-1]["blocks"]), [])

    def test_a_request_is_rejected_on_github_before_the_note_is_passed(self):
        self.request()
        self.press()
        order, answer, store = [], self.bot.github.answer, self.bot.inbox.store
        self.bot.github.answer = lambda *args: (order.append("github"), answer(*args))
        self.bot.inbox.store = lambda *args: (order.append("note"), store(*args))
        self.assertEqual(self.send(), {})
        self.assertEqual(order, ["github", "note"])
        (_, sent), = self.server.answers
        self.assertEqual(sent["state"], "rejected")
        self.assertNotIn("Name the sender", json.dumps(sent))
        stored, = self.answers()
        self.assertRegex(stored["id"], r"^change-[0-9a-f]{12}$")
        self.assertEqual((stored["answer"], stored["finding"], stored["note"], stored["run"]), ("change-text", "F-003", NOTE, 1))
        self.assertIn(stored["fingerprint"], sent["comment"])
        self.assertIn("rejected on GitHub", self.shown())
        self.bot.press(self.body("approved"), self.replies.append)
        self.assertEqual(len(self.server.answers), 1)

    def test_another_user_changes_nothing(self):
        self.analysis()
        self.press(user="U0OTHER")
        self.assertEqual(self.slack.windows, [])
        self.assertIn("Only the owner", self.replies[0])
        self.press()
        self.assertIn("Only the owner", self.send(user="U0OTHER")["note"])
        self.assertEqual((self.answers(), self.slack.updates), ([], []))

    def test_a_wrong_note_keeps_the_window_open(self):
        self.request()
        self.press()
        for note, reason in (("x" * 2001, "2,000"), (f"It uses {SECRET}", "secret"), ("password: hunter2-long", "secret"), (" \n", "note"), (None, "note")):
            with self.subTest(note=(note or "")[:20]):
                self.assertIn(reason, self.send(note=note)["note"])
        self.assertIn("choice", self.send(choice=None))
        self.assertIn("choice", self.send(choice="approved"))
        self.assertEqual((self.answers(), self.server.answers, self.slack.updates), ([], [], []))
        self.assertEqual(self.send(note="x" * 2000), {})

    def test_only_the_first_answer_counts(self):
        self.analysis()
        self.press()
        self.bot.answer(self.body("continue"), self.replies.append)
        self.assertIn("already", self.send()["note"])
        self.press()
        self.assertEqual(len(self.slack.windows), 1)
        self.assertRegex(self.replies[-1], r"^This request already has an answer.*nothing\.$")
        self.request()
        self.press()
        self.bot.press(self.body("approved"), self.replies.append)
        self.assertIn("already", self.send()["note"])
        self.assertEqual([answer["answer"] for answer in self.answers()], ["continue"])
        self.assertEqual([sent["state"] for _, sent in self.server.answers], ["approved"])

    def test_without_a_confirmed_rejection_the_note_comes_back(self):
        for status, shown in ((500, "unknown"), (422, "Nothing was approved")):
            with self.subTest(status):
                self.slack.posts.clear()
                self.request(status)
                self.press()
                self.server.answer_status = status
                before = len(self.slack.posts)
                self.assertEqual(self.send(), {})
                self.server.answer_status = None
                self.assertEqual(self.answers(), [])
                back, = self.slack.posts[before:]
                self.assertEqual(back["only"], SLACK_OWNER)
                text = "".join(block["text"]["text"] for block in back["blocks"])
                self.assertIn("&lt;!channel&gt; &amp; *not bold*", text)
                self.assertIn(shown, text + self.shown())
        # After an unknown result, the owner can press again.
        self.assertEqual(self.names(self.slack.updates[1]["blocks"]), ["approved", "rejected", messages.CHANGE])

    def test_a_changed_text_is_not_rejected(self):
        self.request()
        self.press()
        self.server.add(1, preview={"source": "F-003", "title": "Another title"})
        self.assertEqual(self.send(), {})
        self.assertEqual((self.answers(), self.server.answers), ([], []))
        self.assertIn("text changed", self.shown())

    def test_a_note_that_cannot_be_stored_comes_back(self):
        self.analysis()
        self.press()
        with unittest.mock.patch.object(Path, "replace", side_effect=OSError("disk full")):
            self.assertIn("not stored", self.send()["note"])
            self.request()
            self.press()
            self.assertEqual(self.send(), {})
        self.assertEqual((self.answers(), len(self.server.answers)), ([], 1))
        self.assertIn("Name the sender", json.dumps(self.slack.posts[-1]["blocks"]))
        self.assertIn("not stored", self.shown())

    def test_a_fourth_version_is_refused_also_after_a_restart(self):
        for number in range(3):
            self.analysis(f"200-{number}")
            self.press()
            self.assertEqual(self.send(), {})
        self.bot = self.start()
        self.analysis("200-3")
        self.press()
        self.request()
        self.press()
        self.assertEqual((len(self.slack.windows), len(self.replies)), (3, 2))
        self.assertIn("3 requests", self.replies[0])
        # Another finding still has its own three.
        self.request(2, source="F-004")
        self.press()
        self.assertEqual(len(self.slack.windows), 4)

    def test_the_configuration_says_how_many_versions_a_finding_gets(self):
        self.bot.most_changes = 1
        for number in range(2):
            self.analysis(f"200-{number}")
            self.press()
            if not number:
                self.assertEqual(self.send(), {})
        self.assertEqual(len(self.slack.windows), 1)
        self.assertIn("1 request ", self.replies[0])

    def test_reads_the_number_like_the_watcher(self):
        # Also the bot needs it, but it has none of the agents' code.
        committed = Path(bot.__file__).parents[1] / "agents" / "config.toml"
        self.assertGreater(bot.most_changes(committed), 0)
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "config.toml"
            for text, expected in (("[root-cause]\nnew_versions = 2", 2), ("[root-cause]\nnew_versions = 5", 5)):
                file.write_text(text)
                self.assertEqual(bot.most_changes(file), expected)
            for text in ("", "[root-cause]", "[root-cause]\nnew_versions = 0", "[root-cause]\nnew_versions = true", '[root-cause]\nnew_versions = "3"', "root-cause = 3", "[root-cause", "[shared]\nnew_versions = 3"):
                file.write_text(text)
                with self.subTest(text), self.assertRaisesRegex(SystemExit, "config.toml"):
                    bot.most_changes(file)
            with self.assertRaises(SystemExit):
                bot.most_changes(Path(folder) / "none")

    def test_two_open_windows_do_not_give_a_fourth_version(self):
        for number in range(2):
            self.analysis(f"200-{number}")
            self.press()
            self.send()
        self.request()
        self.press()
        first = self.slack.windows[-1]
        self.analysis("200-9")
        body = self.body()
        body["message"]["ts"] = "8"
        self.bot.open_window(body, self.replies.append)
        self.assertEqual(self.send(), {})
        self.slack.windows.append(first)
        self.assertIn("3 requests", self.send()["note"])
        self.assertEqual((len(self.answers()), self.server.answers), (3, []))

    def test_a_window_from_before_a_restart_says_so(self):
        self.analysis()
        self.press()
        self.assertIn("restarted", self.send(on=self.start())["note"])
        self.assertEqual(self.answers(), [])

    def test_a_window_that_slack_does_not_open_is_reported(self):
        self.analysis()
        self.slack.refuse = lambda message: message.get("type") == "modal"
        self.press()
        self.assertIn("window", self.replies[0])


if __name__ == "__main__":
    unittest.main()
