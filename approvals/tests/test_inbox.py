import json
import os
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

import bot
from inbox import Inbox
from tests.samples import CLOSE, OWNER, RERUN, FakeServer, connect
from tests.test_bot import SLACK_OWNER, FakeSlack

PRINT = "f" * 64
SECRET = "planted-Value-4711"
FILE_LINK = f"https://github.com/{OWNER}/ai-test-flow/blob/{'a' * 40}/docs/decisions/0001-colour.md?plain=1#L1-L3"


class LocalMessages(unittest.TestCase):
    """Files of the watcher, as the owner sees and answers them in Slack."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.server, self.slack, self.replies = FakeServer(), FakeSlack(), []
        self.bot = self.start()

    def start(self) -> bot.Bot:
        return bot.Bot(connect(self.server), self.slack, SLACK_OWNER, "C1", [SECRET], Inbox(self.folder), 3)

    def write(self, id="200-a", kind="question", name=None, **more):
        message = {"id": id, "kind": kind, "run": 200, "text": "Chatwoot v1: 4 new failures.\n- TC-001: new"}
        if kind == "analysis":
            message |= {"finding": "F-003", "fingerprint": PRINT}
        message = {field: value for field, value in {**message, **more}.items() if value is not None}
        path = self.folder / (name or f"{id}.json")
        path.write_text(json.dumps(message), encoding="utf-8")
        # Old enough that the bot does not wait for a rerun.
        os.utime(path, (time.time() - 600, time.time() - 600))

    def show(self, *arguments, **more) -> list[dict]:
        self.slack.posts.clear()
        self.write(*arguments, **more)
        self.bot.poll()
        return self.slack.posts

    def buttons(self, index=-1) -> list[dict]:
        return [item for block in self.slack.posts[index]["blocks"] if block["type"] == "actions" for item in block["elements"]]

    def press(self, name="investigate", user=SLACK_OWNER, index=-1, on=None):
        button = next(item for item in self.buttons(index) if item["action_id"] == name)
        body = {"user": {"id": user}, "actions": [button], "message": {"ts": "1", "blocks": self.slack.posts[index]["blocks"]}}
        (on or self.bot).answer(body, self.replies.append)

    def answers(self) -> list[dict]:
        return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(self.folder.glob("*.answer.json"))]

    def test_each_kind_has_exactly_its_buttons(self):
        expected = {"alert": [], "known": [], "question": ["investigate"], "remaining": ["investigate"], "analysis": ["continue", "request-changes", "keep-private"], "notice": []}
        for number, (kind, names) in enumerate(expected.items()):
            with self.subTest(kind):
                post, = self.show(f"200-{number}", kind)
                self.assertEqual([button["action_id"] for button in self.buttons()], names)
                shown = json.dumps(post["blocks"])
                self.assertIn("4 new failures", shown)
                self.assertIn(f"https://github.com/{OWNER}/ai-test-flow-tests/actions/runs/200", shown)

    def test_a_file_that_does_not_fit_is_named_and_not_shown(self):
        wrong = {"kind": "merge", "run": "200", "text": " ", "finding": "x", "fingerprint": "x", "buttons": ["approved"]}
        cases = [{field: value} for field, value in wrong.items()]
        cases += [{"run": True}, {"run": None}, {"text": None}, {"kind": None}, {"kind": ["alert"]}, {"kind": "stats"}, {"kind": "analysis", "fingerprint": None},
                  {"kind": "analysis", "finding": None}, {"text": "x" * 1_000_001}, {"name": "200-other.json"}, {"id": "a b"}, {"text": f"HIDDEN {SECRET}"}]  # fmt: skip
        for number, change in enumerate(cases):
            with self.subTest(str(change)[:80]):
                for path in self.folder.iterdir():
                    path.unlink()
                self.bot = self.start()
                post, = self.show(**{"id": f"200-{number}", **change})
                shown = json.dumps(post)
                self.assertIn(change.get("name") or f"{change.get('id') or f'200-{number}'}.json", shown)
                self.assertNotIn("4 new failures", shown)
                self.assertNotIn("HIDDEN", shown)
                self.assertNotIn(SECRET, shown)
                self.assertEqual(self.buttons(), [])
        for number, text in enumerate(("{", "[]", "[" * 100_000)):
            (self.folder / f"broken-{number}.json").write_text(text)
        self.slack.posts.clear()
        self.bot.poll()
        self.assertEqual(len(self.slack.posts), 3)

    def test_text_that_looks_like_slack_formatting_stays_text(self):
        post, = self.show(text="<!channel> <https://evil.example|click> *bold*")
        texts = [item for block in post["blocks"] if block["type"] == "rich_text" for part in block["elements"] for item in part["elements"]]
        self.assertIn({"type": "text", "text": "<!channel> <https://evil.example|click> *bold*"}, texts)

    def test_a_long_text_is_complete_and_only_the_last_part_has_buttons(self):
        lines = [f"- TC-{number:03}: same cause, F-003, \"Error: quote {number}\"" for number in range(400)]
        posts = self.show(kind="analysis", text="\n".join(lines))
        self.assertGreater(len(posts), 1)
        shown = json.dumps([post["blocks"] for post in posts])
        for number in range(400):
            self.assertIn(f"TC-{number:03}: same cause", shown)
        self.assertEqual([bool(self.buttons(index)) for index in range(len(posts))], [False] * (len(posts) - 1) + [True])

    def test_an_answer_is_stored_for_the_watcher(self):
        self.show()
        self.press()
        answer, = self.answers()
        self.assertEqual((answer["id"], answer["answer"], set(answer)), ("200-a", "investigate", {"id", "answer", "time"}))
        self.assertRegex(answer["time"], r"^\d{4}-\d\d-\d\dT[\d:]+\+00:00$")
        shown = json.dumps(self.slack.updates[-1])
        self.assertIn("You pressed Investigate", shown)
        # The bot cannot know whether the watcher runs.
        self.assertIn("waits for the watcher", shown)
        self.assertNotIn('"actions"', shown)
        self.assertEqual([path.name for path in self.folder.glob("*.tmp")], [])

    def test_the_answer_to_an_analysis_names_the_shown_draft(self):
        for number, name in enumerate(("continue", "keep-private")):
            self.show(f"200-{number}", "analysis")
            self.press(name)
            self.assertEqual((self.answers()[-1]["answer"], self.answers()[-1]["fingerprint"]), (name, PRINT))
        self.assertEqual([button["text"]["text"] for button in self.buttons()], ["Continue", "Request changes", "Cancel"])
        self.assertIn("You pressed Cancel", json.dumps(self.slack.updates[-1]))

    def test_another_user_changes_nothing(self):
        self.show()
        self.press(user="U0OTHER")
        self.assertEqual((self.answers(), self.slack.updates), ([], []))
        self.assertIn("Only the owner", self.replies[0])

    def test_only_the_first_press_counts_also_after_a_restart(self):
        self.show(kind="analysis")
        self.press("continue")
        first = self.answers()
        self.press("keep-private")
        self.press("keep-private", on=self.start())
        self.assertEqual(self.answers(), first)
        self.assertEqual(len(self.replies), 2)
        self.assertIn("changed nothing", self.replies[1])

    def test_two_presses_at_once_give_one_answer(self):
        self.show(kind="analysis")
        threads = [threading.Thread(target=self.press, args=(name,)) for name in ("continue", "keep-private") * 5]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((len(self.answers()), len(self.replies)), (1, 9))

    def test_a_press_works_while_the_bot_is_busy(self):
        self.show()
        with self.bot.lock:
            thread = threading.Thread(target=self.press)
            thread.start()
            thread.join(5)
            self.assertEqual(len(self.answers()), 1)

    def test_a_message_that_changed_or_is_gone_takes_no_answer(self):
        self.show(kind="analysis")
        self.write(kind="analysis", text="Another text")
        self.press("continue")
        self.assertEqual(self.answers(), [])
        self.assertIn("Nothing was stored", json.dumps(self.slack.updates[-1]))
        (self.folder / "200-a.json").unlink()
        self.press("continue")
        self.assertEqual(self.answers(), [])

    def test_a_forged_button_takes_no_answer(self):
        self.show()
        button = {**self.buttons()[0], "action_id": "continue"}
        for changed in (button, {**button, "action_id": "investigate", "value": f"../x/{PRINT}"}):
            self.bot.answer({"user": {"id": SLACK_OWNER}, "actions": [changed], "message": {"ts": "1", "blocks": []}}, self.replies.append)
        self.assertEqual(list(self.folder.rglob("*.answer.json")), [])

    def test_an_answer_that_cannot_be_stored_keeps_the_buttons(self):
        self.show()
        with unittest.mock.patch.object(Path, "replace", side_effect=OSError("disk full")):
            self.press()
        self.assertEqual((self.answers(), self.slack.updates), ([], []))
        self.assertIn("not stored", self.replies[0])
        self.press()
        self.assertEqual(len(self.answers()), 1)

    def test_shows_each_message_once_also_after_a_restart(self):
        self.show()
        (self.folder / "broken.json").write_text("{")
        self.bot.poll()
        self.start().poll()
        self.assertEqual(len(self.slack.posts), 2)

    def test_does_not_repeat_a_message_when_the_folder_is_read_only(self):
        with unittest.mock.patch.object(Path, "touch", side_effect=OSError("read-only")):
            self.show()
            self.bot.poll()
        self.assertEqual(len(self.slack.posts), 1)

    def test_tries_again_after_an_outage(self):
        self.write()
        self.server.down = True
        self.bot.poll()
        self.server.down = False
        self.slack.refuse = lambda message: True
        self.bot.poll()
        self.assertEqual(self.slack.posts, [])
        self.slack.refuse = lambda message: False
        self.bot.poll()
        self.assertEqual(len(self.slack.posts), 1)

    def test_a_missing_folder_is_no_error(self):
        bot.Bot(connect(self.server), self.slack, SLACK_OWNER, "C1", [], Inbox(self.folder / "none"), 3).poll()
        self.assertEqual(self.slack.posts, [])

    def test_ignores_answers_and_unfinished_files(self):
        for name in ("200-a.answer.json", "200-b.json.tmp"):
            (self.folder / name).write_text("{")
        self.bot.poll()
        self.assertEqual(self.slack.posts, [])

    # Investigate in a request to close a bug (FR-043)

    def ask_to_close(self, watched=True, **preview):
        self.server.add(1, preview={**CLOSE, **preview})
        self.bot.poll()
        if watched:
            (self.folder / "watcher.alive").touch()

    def investigate(self, name="investigate-retest", user=SLACK_OWNER, on=None):
        target = on or self.bot
        button = next(item for item in self.buttons() if item["action_id"] == name)
        blocks = self.slack.updates[-1]["blocks"] if self.slack.updates else self.slack.posts[-1]["blocks"]
        body = {"user": {"id": user}, "actions": [button], "message": {"ts": "1", "blocks": blocks}}
        (target.investigate if name == "investigate-retest" else target.press)(body, self.replies.append)

    def left(self) -> list[str]:
        """The buttons that the updated message still has."""
        return [item["action_id"] for block in self.slack.updates[-1]["blocks"] if block["type"] == "actions" for item in block["elements"]]

    def test_investigate_is_stored_and_the_request_still_waits(self):
        self.ask_to_close()
        self.assertEqual([button["action_id"] for button in self.buttons()], ["approved", "rejected", "investigate-retest"])
        self.assertIn("TC-005", json.dumps(self.slack.posts[-1]["blocks"][-3:]))
        self.investigate()
        answer, = self.answers()
        self.assertEqual({**answer, "time": ""}, {"id": "retest-200", "answer": "investigate", "run": 200, "cases": ["TC-005"], "time": ""})
        self.assertEqual((self.server.answers, self.left()), ([], ["approved", "rejected"]))
        self.assertIn("You pressed Investigate", json.dumps(self.slack.updates[-1]))
        self.investigate("approved")
        self.assertEqual([body["state"] for _, body in self.server.answers], ["approved"])

    def test_no_investigate_without_an_unexplained_failure(self):
        self.ask_to_close(investigate=[])
        self.assertEqual([button["action_id"] for button in self.buttons()], ["approved", "rejected"])
        self.assertNotIn("Investigate", json.dumps(self.slack.posts))

    def test_investigate_by_another_user_changes_nothing(self):
        self.ask_to_close()
        self.investigate(user="U0OTHER")
        self.assertEqual((self.answers(), self.slack.updates), ([], []))
        self.assertIn("Only the owner", self.replies[0])

    def test_investigate_works_once_for_each_run_also_after_a_restart(self):
        self.ask_to_close()
        self.investigate()
        first = self.answers()
        self.investigate()
        self.investigate(on=self.start())
        self.assertEqual(self.answers(), first)
        self.assertEqual(len(self.replies), 2)
        self.assertIn("already", self.replies[1])

    def test_investigate_after_the_request_was_answered_stores_nothing(self):
        for change in ("approved", "text"):
            with self.subTest(change):
                self.replies.clear()
                self.ask_to_close()
                if change == "text":
                    self.server.add(1, preview={**CLOSE, "text": "Something else"})
                else:
                    self.investigate("approved")
                    # GitHub may still list the run as waiting for a moment.
                    self.server.runs[1]["run"]["status"] = "waiting"
                updates = len(self.slack.updates)
                self.investigate()
                self.assertEqual((self.answers(), len(self.slack.updates), len(self.replies)), ([], updates, 1))
                self.slack.updates.clear()
                self.bot = self.start()

    def test_investigate_without_a_watcher_says_so_and_can_be_pressed_again(self):
        self.ask_to_close(watched=False)
        self.investigate()
        alive = self.folder / "watcher.alive"
        alive.touch()
        # Left behind by a watcher that crashed.
        os.utime(alive, (time.time() - 600, time.time() - 600))
        self.investigate()
        self.assertEqual((self.answers(), self.slack.updates), ([], []))
        self.assertEqual(["not running" in reply for reply in self.replies], [True, True])
        alive.touch()
        self.investigate()
        self.assertEqual(len(self.answers()), 1)

    def test_investigate_can_be_pressed_again_after_an_error(self):
        self.ask_to_close()
        self.server.down = True
        self.investigate()
        self.server.down = False
        with unittest.mock.patch.object(Path, "replace", side_effect=OSError("disk full")):
            self.investigate()
        self.assertEqual((self.answers(), self.slack.updates, len(self.replies)), ([], [], 2))
        self.investigate()
        self.assertEqual(len(self.answers()), 1)

    def test_investigate_does_not_bring_back_the_buttons_of_a_pressed_request(self):
        self.ask_to_close()
        # Approve was pressed while GitHub answered the question of Investigate.
        self.bot.pressed.add(("ai-test-flow", 1))
        self.investigate()
        self.assertEqual((self.answers(), self.slack.updates), ([], []))

    # Rerun

    def press_rerun(self, user=SLACK_OWNER, index=-1):
        button = next(item for item in self.buttons(index) if item["action_id"] == "rerun")
        body = {"user": {"id": user}, "actions": [button], "message": {"ts": "7", "blocks": self.slack.posts[index]["blocks"]}}
        self.bot.press(body, self.replies.append)

    def updated(self) -> tuple[str, list[str]]:
        blocks = self.slack.updates[-1]["blocks"]
        return json.dumps(blocks), [item["action_id"] for block in blocks if block["type"] == "actions" for item in block["elements"]]

    def test_rerun_is_offered_only_where_the_spec_says_so(self):
        self.server.add(300, **RERUN)
        expected = {"alert": ["rerun"], "known": [], "question": ["investigate", "rerun"], "remaining": ["investigate"],
                    "analysis": ["continue", "request-changes", "keep-private", "rerun"], "notice": []}
        for number, (kind, names) in enumerate(expected.items()):
            with self.subTest(kind):
                # The waiting step has no message of its own.
                post, = self.show(f"200-{number}", kind)
                self.assertEqual([button["action_id"] for button in self.buttons()], names)
                # What is approved is shown: version, tests, commit and fingerprint.
                for text in ("Chatwoot v4.20.3", "TC-002", "a" * 40, "Fingerprint"):
                    self.assertEqual(text in json.dumps(post["blocks"]), "rerun" in names)
        # A failure of another run.
        self.show("201-a", "alert", run=201)
        self.assertEqual(self.buttons(), [])

    def test_rerun_answers_github_and_keeps_the_other_buttons(self):
        self.server.add(300, **RERUN)
        self.show(kind="analysis")
        self.press_rerun()
        (run, body), = self.server.answers
        self.assertEqual((run, body["state"], body["environment_name"]), (300, "approved", "spec-approval"))
        shown, names = self.updated()
        self.assertEqual(names, ["continue", "request-changes", "keep-private"])
        self.assertIn("The same tests run again", shown)
        self.assertEqual(self.answers(), [])
        # A second press of the old button.
        self.press_rerun()
        self.assertEqual(len(self.server.answers), 1)
        self.assertIn("already has an answer", self.replies[0])
        self.press("continue")
        self.assertEqual(self.answers()[0]["answer"], "continue")

    def test_the_result_of_a_rerun_follows_in_the_thread(self):
        for conclusion, text in (("success", "intermittent"), ("failure", "ended with: failure")):
            with self.subTest(conclusion):
                self.server, self.slack = FakeServer(), FakeSlack()
                self.bot = self.start()
                self.server.add(300, **RERUN)
                self.show(f"200-{conclusion}", "alert")
                self.press_rerun()
                self.assertEqual(self.updated()[1], [])
                self.server.finish(300, conclusion)
                self.bot.poll()
                self.bot.poll()
                self.assertEqual((len(self.slack.posts), self.slack.posts[-1]["thread_ts"]), (2, "7"))
                self.assertIn(text, self.slack.posts[-1]["text"])
                self.assertIn("actions/runs/300", self.slack.posts[-1]["text"])

    def test_rerun_only_for_the_owner_and_only_while_it_waits(self):
        self.server.add(300, **RERUN)
        self.show(kind="question")
        self.press_rerun(user="U0OTHER")
        self.assertEqual((self.server.answers, self.slack.updates), ([], []))
        self.server.finish(300, "failure")
        self.press_rerun()
        shown, names = self.updated()
        self.assertEqual((self.server.answers, names), ([], ["investigate"]))
        self.assertIn("Nothing was repeated", shown)
        # It ended, so a later message does not offer it.
        self.show("200-b", "question")
        self.assertEqual([button["action_id"] for button in self.buttons()], ["investigate"])

    def test_without_an_answer_of_github_rerun_can_be_pressed_again(self):
        self.server.add(300, **RERUN)
        self.show(kind="alert")
        self.server.down = True
        self.press_rerun()
        self.assertEqual(self.updated()[1], ["rerun"])
        self.server.down = False
        self.press_rerun()
        self.assertEqual(len(self.server.answers), 1)

    def test_a_new_alert_waits_shortly_for_its_rerun(self):
        def fresh(id, kind):
            self.write(id, kind)
            os.utime(self.folder / f"{id}.json")
            self.bot.poll()

        fresh("200-a", "alert")
        self.assertEqual(self.slack.posts, [])
        self.server.add(300, **RERUN)
        self.bot.poll()
        self.assertEqual([button["action_id"] for button in self.buttons()], ["rerun"])
        # Without one, it comes after two minutes. Other kinds never wait.
        self.server.finish(300, "failure")
        self.slack.posts.clear()
        fresh("200-b", "question")
        self.assertEqual(self.slack.posts, [])
        fresh("200-c", "remaining")
        fresh("200-d", "analysis")
        self.assertEqual(len(self.slack.posts), 2)
        os.utime(self.folder / "200-b.json", (time.time() - 121, time.time() - 121))
        self.bot.poll()
        self.assertEqual(len(self.slack.posts), 3)

    def test_a_notice_can_belong_to_no_run(self):
        shown = json.dumps(self.show("0-a", "notice", run=0, text="No new version"))
        self.assertIn("No new version", shown)
        self.assertNotIn("actions/runs", shown)
        self.assertIn("cannot be shown", json.dumps(self.show("0-b", "question", run=0)))

    # /stats

    def ask_stats(self, text="", user=SLACK_OWNER, watched=True):
        if watched:
            (self.folder / "watcher.alive").touch()
        self.bot.stats({"user_id": user, "text": text}, self.replies.append)

    def test_stats_passes_the_question_to_the_watcher(self):
        for text, finding in (("", ""), ("F-003", "F-003"), ("  f-003 ", "F-003")):
            with self.subTest(text):
                self.ask_stats(text)
                path, = self.folder.glob("stats-*.answer.json")
                question = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual((f"{question['id']}.answer.json", question["answer"], question["finding"]), (path.name, "stats", finding))
                path.unlink()
        self.assertEqual((len(self.replies), self.slack.posts), (3, []))

    def test_stats_only_for_the_owner_with_a_real_name_and_a_running_watcher(self):
        self.ask_stats(user="U0OTHER")
        self.ask_stats("F-3 <!channel>")
        (self.folder / "watcher.alive").unlink()
        self.ask_stats(watched=False)
        self.assertEqual(self.answers(), [])
        for text, reply in zip(("Only the owner", "/stats F-003", "not running"), self.replies, strict=True):
            self.assertIn(text, reply)

    def test_stats_that_cannot_be_asked_say_so(self):
        with unittest.mock.patch.object(Path, "replace", side_effect=OSError("disk full")):
            self.ask_stats()
        self.assertIn("not stored", self.replies[0])

    def test_the_statistics_are_visible_only_to_the_owner(self):
        text = "Analysis of 2026-12-27 15:39 UTC\n\nTokens: 134,277 in, of these 66,739 from the cache, and 2,838 out"
        posts = self.show("stats-0123456789ab", "stats", run=0, text=text)
        self.assertEqual([post["only"] for post in posts], [SLACK_OWNER])
        shown = json.dumps(posts)
        self.assertIn("134,277", shown)
        self.assertNotIn("actions/runs", shown)
        self.assertEqual(self.buttons(), [])
        # Every part of a long answer too, and nothing else is hidden like this.
        posts = self.show("stats-0123456789ac", "stats", run=0, text="A line of the statistics\n" * 1000)
        self.assertGreater(len(posts), 1)
        self.assertEqual({post.get("only") for post in posts}, {SLACK_OWNER})
        self.assertNotIn("only", self.show()[0])

    # /ask

    def ask(self, text="Which lamps?", user=SLACK_OWNER, watched=True):
        if watched:
            (self.folder / "watcher.alive").touch()
        self.bot.ask({"user_id": user, "text": text}, self.replies.append)

    def show_answer(self, id="answer-0123456789ab", kind="answer", source=None, **more):
        source = {"name": "0001: Colour (decision, 2026-12-20)", "quote": "We chose blue lanterns.", "link": FILE_LINK, **(source or {})}
        content = {"question": "Which <!channel> lamps?", "parts": [{"text": "Blue ones, *bold*.", "sources": [source]}], "run": 0, "text": "Cost: $0.13", **more}
        return self.show(id, kind, **content)

    def test_ask_passes_the_question_to_the_watcher(self):
        self.ask("  Why is `password=letmein123` in a test?  ")
        question, = self.answers()
        self.assertRegex(question["id"], r"^ask-[0-9a-f]{12}$")
        self.assertEqual((question["answer"], question["question"]), ("ask", "Why is `password=letmein123` in a test?"))
        self.assertIn("additional cost", self.replies[0])
        self.assertEqual(self.slack.posts, [])

    def test_ask_refuses_and_stores_nothing(self):
        self.ask(user="U0OTHER")
        self.ask("  ")
        self.ask("x" * 1_001)
        self.ask(f"Is {SECRET} right?")
        self.ask("Is xoxb-" + "1234567890 right?")
        (self.folder / "watcher.alive").unlink()
        self.ask(watched=False)
        self.assertEqual(self.answers(), [])
        for text, reply in zip(("Only the owner", "/ask May", "1001", "secret", "secret", "not running"), self.replies, strict=True):
            self.assertIn(text, reply)
            self.assertNotIn(SECRET, reply)

    def test_an_answer_shows_question_quote_and_link_as_plain_text(self):
        post, = self.show_answer()
        items = [item for block in post["blocks"] if block["type"] == "rich_text" for part in block["elements"] for item in part["elements"]]
        for text in ("Which <!channel> lamps?", "Blue ones, *bold*.", "We chose blue lanterns.", "Cost: $0.13"):
            self.assertIn({"type": "text", "text": text}, items)
        self.assertIn({"type": "link", "url": FILE_LINK, "text": "0001: Colour (decision, 2026-12-20)"}, items)
        self.assertNotIn("only", post)
        self.assertEqual([button["action_id"] for button in self.buttons()], ["helpful", "wrong"])

    def test_the_parts_of_a_long_answer_name_no_run(self):
        posts = self.show_answer(parts=[{"text": f"Statement {number}", "sources": []} for number in range(60)])
        self.assertIn("Part 1 of 2", json.dumps(posts[0]))
        self.assertNotIn("Run 0", json.dumps(posts))
        self.assertEqual([bool(self.buttons(index)) for index in range(len(posts))], [False, True])

    def test_no_answer_has_no_buttons(self):
        post, = self.show_answer(kind="no-answer", parts=[], text="The limit of today is reached")
        self.assertIn("limit of today", json.dumps(post))
        self.assertEqual(self.buttons(), [])

    def test_helpful_and_wrong_only_count(self):
        for number, name in enumerate(("helpful", "wrong")):
            self.show_answer(f"answer-00000000000{number}")
            self.press(name, user="U0OTHER")
            self.press(name)
            self.press(name)
            stored = json.loads((self.folder / f"answer-00000000000{number}.answer.json").read_text(encoding="utf-8"))
            self.assertEqual((stored["answer"], set(stored)), (name, {"id", "answer", "time"}))
            self.assertIn("changes nothing else", json.dumps(self.slack.updates[-1]))
        self.assertEqual(len(self.answers()), 2)

    def test_only_links_to_our_sources(self):
        run = f"https://github.com/{OWNER}/ai-test-flow-tests/actions/runs/7"
        for number, link in enumerate((run, "https://www.chatwoot.com/hc/user-guide/articles/1677-labels")):
            self.assertIn(link, json.dumps(self.show_answer(f"answer-10000000000{number}", source={"link": link})))
        wrong = ["https://evil.example/x", FILE_LINK.replace(OWNER, "someone-else"), FILE_LINK.replace("ai-test-flow/", "other/"), FILE_LINK.replace("docs/", "../../../"),
                 FILE_LINK.replace("https", "http"), "javascript:alert(1)", f"{run}\n", "https://www.chatwoot.com/hc/user-guide/../../x", "https://www.chatwoot.com.evil.example/hc/user-guide/x", ""]  # fmt: skip
        for number, link in enumerate(wrong):
            with self.subTest(link):
                shown = json.dumps(self.show_answer(f"answer-2000000000{number:02}", source={"link": link}))
                self.assertIn("cannot be shown", shown)
                self.assertNotIn("Blue ones", shown)

    def test_an_answer_that_does_not_fit_is_not_shown(self):
        part = {"text": "Blue ones", "sources": []}
        cases = [{"question": None}, {"question": " "}, {"question": 5}, {"parts": None}, {"parts": "x"}, {"parts": ["x"]}, {"parts": [{**part, "more": 1}]}, {"parts": [{"text": "Blue ones"}]},
                 {"parts": [{**part, "text": " "}]}, {"parts": [{**part, "sources": [{"name": "Blue ones"}]}]}, {"run": 5}, {"finding": "F-001"}, {"kind": "notice"},
                 {"question": f"Blue ones {SECRET}"}, {"source": {"quote": f"Blue ones {SECRET}"}}, {"source": {"name": "Blue ones dev.azure.com/x"}}]  # fmt: skip
        for number, change in enumerate(cases):
            with self.subTest(change):
                shown = json.dumps(self.show_answer(f"answer-3000000000{number:02}", **change))
                self.assertIn("cannot be shown", shown)
                self.assertNotIn("Blue ones", shown)

    def test_an_answer_may_quote_text_about_secrets(self):
        self.assertIn("letmein123", json.dumps(self.show_answer(source={"quote": "A planted `password=letmein123` is found"})))


if __name__ == "__main__":
    unittest.main()
