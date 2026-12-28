import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import settings
from connections import Cancelled
from knowledge import answer, ask, sources
from knowledge.tests.samples import SECRET, repositories
from knowledge.tests.test_answer import Fake, reply
from root_cause import start
from root_cause.tests.samples import CONFIG_FILE
from inbox import Inbox  # isort: skip
from messages import is_source  # isort: skip

GUESS = {"text": "The colour of the lanterns was a decision."}
FOUND = reply({"text": "Blue ones.", "sources": [{"passage": 1, "quote": "We chose blue lanterns."}]})


class Commands(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        repositories(self.root)
        self.runs = mock.Mock(**{"finished.return_value": []})
        for patch in (mock.patch.object(ask, "FILE", self.root / "agent-runs" / "knowledge" / "search.db"), mock.patch.object(ask, "fetch"),
                      mock.patch.object(ask, "HELP_CENTER", self.root / "agent-runs" / "knowledge" / "help-center.json"),
                      mock.patch.object(ask, "test_runs", lambda: self.runs), mock.patch.object(sources, "ROOT", self.root),
                      mock.patch.object(sources, "mask", side_effect=list), mock.patch.dict("os.environ", APP_PASSWORD=SECRET)):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)

    def run_command(self, *arguments: str) -> tuple[int, str]:
        with redirect_stdout(io.StringIO()) as output:
            code = ask.main(list(arguments))
        return code, output.getvalue()


class AskTest(Commands):
    def test_update_then_search(self):
        code, text = self.run_command("update")
        self.assertEqual(code, 0)
        self.assertIn("requirement", text)
        self.assertEqual([call.args[0].name for call in ask.fetch.call_args_list], [self.root.name, "ai-test-flow-tests"])
        code, text = self.run_command("search", "which", "lantern")
        self.assertEqual(code, 0)
        for wanted in ("1. 0001: Colour", "decision, 2026-12-20", "We chose blue lanterns.", "https://github.com/someone/ai-test-flow/blob/"):
            self.assertIn(wanted, text)

    def test_sync_adds_the_help_center(self):
        def sync(file):
            ask.write_whole(file, {"17-lamps": {"title": "How to buy a lamp", "date": "2026-10-20", "text": "Go to **Shop**.\n\n## Payment\n\nPay with a banknote.\n"}})

        self.assertIn("Without the Chatwoot help center", self.run_command("update")[1])
        with mock.patch.object(ask.help_center, "sync", sync):
            self.assertIn("2 help center", self.run_command("sync")[1])
        passage, = ask.search.search(ask.FILE, "banknote", 5)
        self.assertEqual((passage.kind, passage.title, passage.date), ("help center", "How to buy a lamp > Payment", "2026-10-20"))
        self.assertTrue(is_source(passage.link, "someone"))
        self.assertIn("(help center, what users are told, 2026-10-20)", ask.name(vars(passage)))

    def test_nothing_found(self):
        self.run_command("update")
        self.assertEqual(self.run_command("search", "pizza"), (0, "Not found\n"))

    def test_search_before_the_first_update(self):
        code, text = self.run_command("search", "lantern")
        self.assertEqual(code, 2)
        self.assertIn("Run update first", text)

    def test_without_the_test_results_the_rest_is_still_built(self):
        self.runs.finished.side_effect = ask.Unavailable("GitHub answered HTTP 500")
        code, text = self.run_command("update")
        self.assertEqual(code, 0)
        self.assertIn("Without the latest test results: GitHub answered HTTP 500", text)
        self.assertIn("0001: Colour", self.run_command("search", "lantern")[1])

    def test_a_failed_update_keeps_the_old_file(self):
        self.run_command("update")
        ask.fetch.side_effect = sources.Refused("git fetch failed")
        self.assertEqual(self.run_command("update")[0], 2)
        self.assertIn("0001: Colour", self.run_command("search", "lantern")[1])

    def test_names_where_a_secret_was(self):
        with mock.patch.object(sources, "mask", side_effect=lambda texts: [None, *texts[1:]]):
            text = self.run_command("update")[1]
        self.assertIn("A real secret was masked here. Replace it, because others may have seen it:", text)
        self.assertIn("line 1", text)


class Questions(Commands):
    """The whole way of a question, with a fake model instead of the container."""

    def setUp(self):
        super().setUp()
        self.answers, self.containers = [GUESS, FOUND], []
        for patch in (mock.patch.object(start, "ROOT", self.root), mock.patch.object(settings, "FILE", CONFIG_FILE), mock.patch.object(start, "run_container", self.container)):
            patch.start()
            self.addCleanup(patch.stop)
        self.run_command("update")

    def container(self, evidence, output, arguments, module, agent):
        self.containers.append((module, agent, sorted(path.name for path in evidence.iterdir())))
        answer.main([*arguments, "--evidence", str(evidence), "--output", str(output)], Fake(*self.answers))

    def ask(self, *words):
        return self.run_command("ask", *(words or ("Which", "lanterns?")))

    def folders(self):
        return sorted((self.root / "agent-runs" / "knowledge" / "questions").glob("*"))

    def earlier(self, day=None, cost: float | None = 0.4, end=True, asked=True):
        """The record of an earlier question."""
        folder = start.new_folder("knowledge/questions")
        (folder / "output").mkdir()
        (folder / "question.json").write_text(json.dumps({"question": "x", "asked": (day or datetime.now()).astimezone().isoformat()}))
        if asked:
            (folder / "output" / "1-guess-request.txt").write_text("x")
            lines = [{"step": "guess", "result": "answered", "seconds": 1, "costUsd": cost}, *([{"step": "end", "result": "answered"}] if end else [])]
            (folder / "output" / "run.jsonl").write_text("\n".join(json.dumps(line) for line in lines))


class QuestionTest(Questions):
    def test_shows_statement_quote_source_date_and_cost(self):
        code, text = self.ask()
        self.assertEqual(code, 0, text)
        for wanted in ("Which lanterns?", "Blue ones.", '"We chose blue lanterns."', "0001: Colour (decision, 2026-12-20)", "https://github.com/someone/ai-test-flow/blob/",
                       f"Knowledge base of {datetime.now():%Y-%m-%d}", "Cost: $0.50"):  # fmt: skip
            self.assertIn(wanted, text)
        self.assertEqual(self.containers, [("knowledge.answer", "knowledge", ["config.toml", "question.json", "search.db"])])

    def test_keeps_a_record_without_a_copy_of_the_search_file(self):
        self.ask()
        folder, = self.folders()
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["output", "question.json"])
        self.assertEqual(json.loads((folder / "question.json").read_text(encoding="utf-8"))["question"], "Which lanterns?")
        self.assertTrue((folder / "output" / "result.json").is_file())

    def test_not_found_names_the_closest_places(self):
        self.answers = [GUESS, reply(missing="Nobody wrote it down.")]
        code, text = self.ask()
        self.assertEqual(code, 0)
        for wanted in ("No information about this in the knowledge base. Nobody wrote it down.", "Closest places", "0001: Colour"):
            self.assertIn(wanted, text)

    def test_says_that_something_was_left_out(self):
        wrong = {"text": "Red ones.", "sources": [{"passage": 1, "quote": "We chose red lanterns."}]}
        self.answers = [GUESS, reply(FOUND["statements"][0], wrong), reply(FOUND["statements"][0], wrong)]
        text = self.ask()[1]
        self.assertIn("1 statement was left out, because its source could not be proven", text)
        self.assertNotIn("Red ones.", text)

    def test_a_secret_is_refused_before_it_is_stored(self):
        with mock.patch.object(sources, "mask", side_effect=lambda texts: [text.replace(SECRET, "[REDACTED]") for text in texts]):
            code, text = self.ask("Is", SECRET, "right?")
        self.assertEqual((code, self.folders(), self.containers), (2, [], []))
        self.assertNotIn(SECRET, text)

    def test_a_secret_in_the_answer_is_not_shown(self):
        with mock.patch.object(sources, "mask", side_effect=lambda texts: [text.replace("Blue", "[REDACTED]") for text in texts]):
            code, text = self.ask()
        self.assertEqual(code, 2)
        self.assertNotIn("Blue ones", text)

    def test_refuses_before_any_cost(self):
        self.assertEqual(self.ask("x" * 1_001)[0], 2)
        self.assertEqual(self.ask(" ")[0], 2)
        ask.FILE.unlink()
        code, text = self.ask()
        self.assertEqual((code, self.folders(), self.containers), (2, [], []))
        self.assertIn("Run update first", text)

    def test_the_limit_of_a_day(self):
        for _ in range(6):
            self.earlier(datetime.now() - timedelta(days=1), cost=0.5)
            self.earlier(asked=False)
        for _ in range(6):
            self.earlier(cost=0.4)
        # 2.40 are used, so one more question of at most 0.50 fits.
        self.assertEqual(self.ask()[0], 0)
        code, text = self.ask()
        self.assertEqual((code, len(self.containers)), (2, 1))
        self.assertIn("limit of today", text)

    def test_an_unknown_cost_counts_as_the_whole_limit(self):
        for _ in range(3):
            self.earlier(cost=None)
            self.earlier(cost=0.1, end=False)
        self.assertEqual((self.ask()[0], self.containers), (2, []))

    def test_no_result(self):
        for problem, words in ((subprocess.TimeoutExpired("docker", 1), "time limit"), (OSError("no docker"), "did not start"), (KeyboardInterrupt(), "Stopped")):
            with mock.patch.object(start, "run_container", side_effect=problem):
                code, text = self.ask()
            self.assertEqual(code, 1)
            self.assertIn(words, text)
        self.assertEqual([path for path in self.root.glob("agent-runs/knowledge/questions/*/evidence")], [])
        self.answers = [Cancelled("The cost limit is reached")]
        self.assertIn("The cost limit is reached", self.ask()[1])

    # /ask in Slack

    def slack(self, id="0123456789ab", question="Which lanterns?", **changes):
        """The message to the owner, read as the bot reads it."""
        inbox = self.root / "agent-runs" / "inbox"
        ask.write_whole(inbox / f"ask-{id}.answer.json", {"id": f"ask-{id}", "answer": "ask", "question": question, "time": "2026-12-28T12:00:00+00:00", **changes})
        ask.answer_slack(inbox)
        file = inbox / f"answer-{id}.json"
        return Inbox(inbox).load(file) if file.is_file() else None

    def test_slack_gets_statement_quote_and_link(self):
        message = self.slack()
        self.assertEqual((message.kind, message.question), ("answer", "Which lanterns?"))
        part, = message.parts
        source, = part["sources"]
        self.assertEqual((part["text"], source["quote"], source["name"]), ("Blue ones.", "We chose blue lanterns.", "0001: Colour (decision, 2026-12-20)"))
        self.assertTrue(is_source(source["link"], "someone"))
        self.assertIn("Cost: $0.50", message.text)

    def test_slack_not_found_names_the_closest_places(self):
        self.answers = [GUESS, reply(missing="Nobody wrote it down.")]
        first, closest = self.slack().parts
        self.assertEqual(first, {"text": "No information about this in the knowledge base. Nobody wrote it down.", "sources": []})
        self.assertIn("not an answer", closest["text"])
        self.assertEqual({source["quote"] for source in closest["sources"]}, {""})

    def test_slack_answers_each_question_once(self):
        self.slack()
        self.slack()
        self.assertEqual(len(self.containers), 1)

    def test_slack_never_repeats_a_question_after_a_stop(self):
        ask.write_whole(self.root / "agent-runs" / "inbox" / "ask-0123456789ab.started", "")
        message = self.slack()
        self.assertEqual((message.kind, self.containers), ("no-answer", []))
        self.assertIn("was stopped", message.text)

    def test_slack_says_why_there_is_no_answer(self):
        for number, (problem, words) in enumerate(((OSError("no docker"), "did not start"), (ValueError("private text"), "ValueError"))):
            with mock.patch.object(start, "run_container", side_effect=problem):
                message = self.slack(f"00000000000{number}")
            self.assertEqual(message.kind, "no-answer")
            self.assertIn(words, message.text)
            self.assertNotIn("private text", message.text)
        for _ in range(6):
            self.earlier(cost=0.5)
        self.assertIn("limit of today", self.slack("000000000009").text)

    def test_slack_a_secret_does_not_stay_in_the_question(self):
        with mock.patch.object(sources, "mask", side_effect=lambda texts: [text.replace(SECRET, "[REDACTED]") for text in texts]):
            message = self.slack(question=f"Is {SECRET} right?")
        self.assertEqual((message.kind, self.containers), ("no-answer", []))
        for file in (self.root / "agent-runs" / "inbox").iterdir():
            self.assertNotIn(SECRET, file.read_text(encoding="utf-8"))

    def test_slack_ignores_a_broken_question(self):
        for change in ({"question": 5}, {"question": " "}, {"answer": "continue"}, {"id": "ask-other"}):
            with self.subTest(change):
                self.assertIsNone(self.slack(**change))
        inbox = self.root / "agent-runs" / "inbox"
        for text in ("{", "[]"):
            (inbox / "ask-0123456789ab.answer.json").write_text(text)
            ask.answer_slack(inbox)
        self.assertEqual(self.containers, [])

    # Metrics

    def test_metrics(self):
        self.earlier(datetime.now() - timedelta(days=8))
        self.earlier(cost=None)
        self.slack()
        ask.write_whole(self.root / "agent-runs" / "inbox" / "answer-0123456789ab.answer.json", {"id": "answer-0123456789ab", "answer": "wrong"})
        self.answers = [GUESS, reply(missing="Nobody wrote it down.")]
        self.ask()
        code, text = self.run_command("metrics", "--days", "7")
        self.assertEqual(code, 0)
        for wanted in ("last 7 days: 3\n", "Answered: 1 (33%)", "Not found: 1 (33%)", "Cancelled: 1 (33%)", "sent back by the check: 0, left out in the end: 0",
                       "Helpful: 0, Wrong: 1, no button: 2", "s on average", "Cost: $1.00, and 1 question with unknown cost"):  # fmt: skip
            self.assertIn(wanted, text)

    def test_metrics_leave_out_the_validation(self):
        ask.answer("Which lanterns?", validation=True)
        self.assertIn("last 7 days: 0", self.run_command("metrics")[1])

    def test_metrics_without_questions(self):
        self.assertEqual(self.run_command("metrics", "--days", "1"), (0, "Questions of the last 1 day: 0\n"))


if __name__ == "__main__":
    unittest.main()
