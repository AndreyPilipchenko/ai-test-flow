import json
from datetime import datetime
from unittest import mock

from knowledge import ask, sources, validate
from knowledge.answer import about
from knowledge.search import all_passages
from knowledge.tests.test_answer import reply
from knowledge.tests.test_ask import FOUND, GUESS, Questions

BLUE = {"path": "docs/decisions/0001-colour.md", "text": "blue lanterns"}
QUESTIONS = [
    {"id": "Q-01", "question": "Which lanterns?", "places": [BLUE], "heldBack": False},
    {"id": "Q-02", "question": "Which colour?", "places": [BLUE], "heldBack": True},
    {"id": "Q-03", "question": "Who paid?", "places": [], "heldBack": False},
    {"id": "Q-04", "question": "Why red lanterns?", "places": [], "heldBack": False},
]
MISSING = reply(missing="Nobody wrote it down.")


class ValidateTest(Questions):
    def setUp(self):
        super().setUp()
        for patch in (mock.patch.object(validate, "FOLDER", self.root / "agent-runs" / "knowledge" / "validation"), mock.patch.object(validate, "load", lambda: json.loads(json.dumps(QUESTIONS)))):
            patch.start()
            self.addCleanup(patch.stop)

    def validate(self, *arguments):
        with mock.patch("sys.stdout") as output:
            code = validate.main(list(arguments))
        return code, "".join(call.args[0] for call in output.write.call_args_list)

    def results(self, *replies):
        """One reply for each question."""
        waiting = list(replies)
        container = self.container

        def next_container(*arguments, **more):
            self.answers = [GUESS, waiting.pop(0)]
            container(*arguments, **more)

        return mock.patch.object(ask.start, "run_container", next_container)

    def judge(self, *keys):
        with mock.patch("builtins.input", side_effect=keys):
            return self.validate("--judge")

    def test_the_whole_validation(self):
        with self.results(FOUND, MISSING, MISSING, FOUND):
            self.assertEqual(self.validate("--answers")[0], 0)
        # Q-02 has no statement, so only Q-01 and the possible correction Q-04 are judged.
        self.assertEqual(self.judge("x", "y", "y", "n", "n")[0], 0)
        code, text = self.validate("--report")
        self.assertEqual(code, 0)
        for wanted in ("among the passages that the model gets | 2 of 2 (100%)", "held back | 1 of 1", "right correction | 1 of 2 (50%)", "Wrongly \"not found\" | 1 of 2 (50%)",
                       "exist in their source | 2 of 2", "in 1 of 1 answers | 1 of 1 (100%)", "Right answers | 1 of 1", "$0.50 on average", f"Knowledge base of {datetime.now():%Y-%m-%d}",
                       '- Wrongly "not found": Q-02', "- Answered without a source for it, or not judged yet: Q-04"):  # fmt: skip
            self.assertIn(wanted, text)

    def test_goes_on_after_the_limit_of_a_day_with_the_same_text(self):
        for _ in range(4):
            self.earlier(cost=0.5)
        code, text = self.validate("--answers")
        self.assertEqual((code, len(self.containers)), (1, 2))
        self.assertIn("limit of today", text)
        self.assertIn("Answers: 2 of 4", text)
        self.assertIn("Only 2 of 4", self.validate("--report")[1])
        self.assertIn("Only 2 of 4", self.validate("--judge")[1])
        ask.FILE.write_bytes(b"a newer knowledge base")
        with mock.patch.object(ask, "spent_today", lambda most: 0):
            self.assertEqual(self.validate("--answers")[0], 0)
        self.assertEqual(len(self.containers), 4)

    def test_stops_when_an_answer_is_cancelled(self):
        with mock.patch.object(ask.start, "run_container", side_effect=OSError("no docker")):
            code, text = self.validate("--answers")
        self.assertEqual((code, validate.stored("answers")), (1, {}))
        self.assertIn("did not start", text)

    def test_judging_can_stop_and_go_on(self):
        with self.results(FOUND, FOUND, MISSING, MISSING):
            self.validate("--answers")
        self.assertEqual(self.judge("y", "y", KeyboardInterrupt())[0], 1)
        self.assertEqual(len(validate.stored("judged")), 1)
        self.assertEqual(self.judge("n", "n")[0], 0)
        text = self.validate("--report")[1]
        self.assertIn("Right answers | 1 of 2 (50%)", text)
        self.assertIn("- A statement is not supported: Q-0", text)

    def test_a_quote_that_does_not_exist_is_reported(self):
        with self.results(FOUND, FOUND, MISSING, MISSING):
            self.validate("--answers")
        answers = validate.stored("answers")
        answers["Q-01"]["statements"][0]["sources"][0]["quote"] = "We chose red lanterns."
        ask.write_whole(validate.FOLDER / "answers.json", answers)
        text = self.validate("--report")[1]
        self.assertIn("exist in their source | 1 of 2", text)
        self.assertIn("- Quote does not exist: Q-01", text)

    def test_the_free_check_leaves_the_help_center_out(self):
        question = {"id": "Q-05", "question": "Which lamp?", "places": [{"path": "help-center/17-lamps", "text": "x"}], "heldBack": False}
        with mock.patch.object(validate, "load", lambda: json.loads(json.dumps([*QUESTIONS, question]))), mock.patch.object(sources, "read", lambda ref: all_passages(ask.FILE)):
            code, text = self.validate()
        self.assertEqual(code, 0)
        self.assertIn("About the help center, so not part of this: 1", text)
        self.assertIn("Without an answer, so not part of this: 2", text)

    def test_the_places_of_an_answer_can_be_found_again(self):
        passage = all_passages(ask.FILE)[0]
        self.assertEqual({"path", "line"} - about(passage).keys(), set())
