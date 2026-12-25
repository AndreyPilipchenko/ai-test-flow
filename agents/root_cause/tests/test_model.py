import json
import sys
import time
import unittest

from pydantic import BaseModel, ConfigDict

from root_cause.model import MODEL, Cancelled, Model, WrongAnswer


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


def model(*events, budget=2.0, seconds=20):
    return Model(budget, seconds, command=[sys.executable, "-c", FAKE, json.dumps(events)])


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
            self.ask(Model(2, 20, command=["no-such-command-4711"]))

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
        command = fake.arguments("instructions", Format)
        self.assertEqual(command[command.index("--max-budget-usd") + 1], "0.3500")
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", command)


if __name__ == "__main__":
    unittest.main()
