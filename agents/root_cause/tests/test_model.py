import dataclasses
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

from pydantic import BaseModel, ConfigDict

import settings
from connections import Claude
from model import Cancelled, Model, WrongAnswer
from root_cause.tests.samples import CONFIG_FILE

CONFIG = settings.load("root-cause", CONFIG_FILE)
MODEL = CONFIG.model


class Format(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: str


INIT = {"type": "system", "subtype": "init", "tools": ["StructuredOutput"], "mcp_servers": [], "model": MODEL}


def result(**change):
    return {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.25,
            "usage": {"input_tokens": 10, "output_tokens": 5}, "structured_output": {"route": "flaky"}, **change}


# Stands in for the claude command: checks its input, then prints the given events.
FAKE = """
import json, sys, time
text = sys.stdin.read()
for event in json.loads(sys.argv[1]):
    if event == "sleep": time.sleep(30)
    else: print(json.dumps(event) if isinstance(event, dict) else event, flush=True)
"""


def model(*events, budget=2.0, seconds=20, config=CONFIG):
    return Model(config, budget, seconds, Claude(config, [sys.executable, "-c", FAKE, json.dumps(events)]))


class ModelTest(unittest.TestCase):
    def ask(self, fake, request="evidence"):
        return fake.ask("instructions", request, Format)

    def test_returns_the_checked_answer_and_its_cost(self):
        fake = model(INIT, result())
        self.assertEqual(self.ask(fake).route, "flaky")
        self.assertEqual(fake.spent, 0.25)
        self.assertEqual(fake.calls[0]["tokens"], {"input_tokens": 10, "output_tokens": 5})

    def test_sends_long_text_with_any_character(self):
        self.assertEqual(self.ask(model(INIT, result()), "ü→\n" * 60_000).route, "flaky")

    def test_stops_at_once_when_anything_else_is_offered(self):
        for change in ({"tools": ["StructuredOutput", "Bash"]}, {"mcp_servers": [{"name": "x"}]}, {"model": "other"},
                       {"tools": None}):
            with self.subTest(change):
                started = time.monotonic()
                with self.assertRaises(Cancelled):
                    self.ask(model({**INIT, **change}, "sleep", result()))
                self.assertLess(time.monotonic() - started, 10)

    def test_stops_when_the_offer_was_not_seen_first(self):
        with self.assertRaises(Cancelled):
            self.ask(model(result()))

    def test_wrong_answers_can_be_sent_back_and_cost_money(self):
        for change in ({"structured_output": {"route": 1}}, {"structured_output": {"route": "flaky", "more": 1}},
                       {"structured_output": None},
                       {"subtype": "error_max_structured_output_retries", "is_error": True, "structured_output": None}):
            with self.subTest(change):
                fake = model(INIT, result(**change))
                with self.assertRaises(WrongAnswer):
                    self.ask(fake)
                self.assertEqual(fake.spent, 0.25)

    def test_other_failures_cancel_and_cost_money(self):
        for change in ({"subtype": "error_max_budget_usd", "is_error": True},
                       {"is_error": True, "result": "Please run /login"}):
            with self.subTest(change):
                fake = model(INIT, result(**change))
                with self.assertRaises(Cancelled):
                    self.ask(fake)
                self.assertEqual(fake.spent, 0.25)

    def test_no_result_cancels(self):
        for events in ((INIT,), (INIT, "not json"), ()):
            with self.subTest(events), self.assertRaises(Cancelled):
                self.ask(model(*events))

    def test_missing_command_cancels(self):
        with self.assertRaises(Cancelled):
            self.ask(Model(CONFIG, 2, 20, Claude(CONFIG, ["no-such-command-4711"])))

    def test_time_limit_ends_the_process(self):
        started = time.monotonic()
        with self.assertRaisesRegex(Cancelled, "time"):
            self.ask(model(INIT, "sleep", result(), seconds=2))
        self.assertLess(time.monotonic() - started, 10)

    def test_the_time_and_cost_limits_cover_all_calls(self):
        fake = model(INIT, result(), budget=0.5)
        self.ask(fake)
        self.ask(fake)
        with self.assertRaisesRegex(Cancelled, "cost"):
            self.ask(fake)
        self.assertEqual(len(fake.calls), 2)
        with self.assertRaisesRegex(Cancelled, "time"):
            self.ask(model(INIT, result(), seconds=0))

    def test_does_not_start_a_call_that_probably_costs_more_than_is_left(self):
        fake = model(INIT, result(), budget=0.6)
        self.ask(fake)
        self.ask(fake)
        with self.assertRaisesRegex(Cancelled, "cost"):
            self.ask(fake)
        self.assertEqual(len(fake.calls), 2)

    def test_each_call_gets_only_what_is_left_and_the_text_stays_off_the_command_line(self):
        fake = model(INIT, result(), budget=0.6)
        self.ask(fake)
        command = fake.connection.arguments("instructions", Format.model_json_schema(), fake.budget - fake.spent)
        self.assertEqual(command[command.index("--max-budget-usd") + 1], "0.3500")
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", command)

    def test_uses_model_and_thinking_level_of_the_configuration(self):
        command = Claude(CONFIG).arguments("instructions", {}, 1)
        self.assertEqual(command[command.index("--model") + 1], CONFIG.model)
        # Without a level, the model's own default applies.
        self.assertNotIn("--effort", command)
        config = dataclasses.replace(CONFIG, model="claude-sonnet-5-6", thinking="high")
        command = Claude(config).arguments("instructions", {}, 1)
        self.assertEqual((command[command.index("--model") + 1], command[command.index("--effort") + 1]), ("claude-sonnet-5-6", "high"))
        with self.assertRaises(Cancelled):
            self.ask(model(INIT, result(), config=config))

    def test_reads_only_in_the_given_folder(self):
        command = Claude(CONFIG, folder=Path.cwd()).arguments("instructions", {}, 1)
        self.assertEqual(command[command.index("--tools") + 1], "Read,Glob,Grep")
        self.assertEqual(command[command.index("--permission-mode") + 1], "dontAsk")
        # It would allow reading everywhere, also of the sign-in.
        self.assertFalse([part for part in command if part.lower().startswith("--allowed")])
        self.assertIn("--safe-mode", command)

    def test_a_reader_gets_exactly_the_tools_for_reading_and_starts_in_its_folder(self):
        reading = ["Glob", "Grep", "Read", "StructuredOutput"]
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "here.txt").touch()
            script = "import os; assert os.path.exists('here.txt')\n" + FAKE
            for tools, accepted in ((reading, True), ([*reading, "Bash"], False), (["StructuredOutput"], False)):
                events = json.dumps([{**INIT, "tools": tools}, result()])
                fake = Model(CONFIG, 2, 20, Claude(CONFIG, [sys.executable, "-c", script, events], Path(folder)))
                if accepted:
                    self.assertEqual(self.ask(fake).route, "flaky")
                else:
                    with self.assertRaises(Cancelled):
                        self.ask(fake)
        with self.assertRaises(Cancelled):
            self.ask(model({**INIT, "tools": reading}, result()))

    def test_accepts_only_a_dated_version_of_the_same_model(self):
        for name in (f"{MODEL}-20261201", f"{MODEL}-2026-12-01"):
            fake = model({**INIT, "model": name}, result())
            self.assertEqual((self.ask(fake).route, fake.calls[0]["model"]), ("flaky", name))
        for name in (f"{MODEL}-fast", f"{MODEL}1", "claude-opus-5"):
            with self.subTest(name), self.assertRaises(Cancelled):
                self.ask(model({**INIT, "model": name}, result()))

    def test_an_answer_without_a_cost_ends_the_run(self):
        with self.assertRaisesRegex(Cancelled, "cost .* not known"):
            self.ask(model(INIT, result(total_cost_usd=None)))


if __name__ == "__main__":
    unittest.main()
