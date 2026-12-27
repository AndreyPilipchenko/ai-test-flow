"""The connection through LangChain, only against a stand-in for OpenAI (spec 005)."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from langchain import chat_models

import settings
from root_cause import graph, group, stats
from root_cause.connections import Claude, LangChain, connect
from root_cause.group import Overview, SameCause
from root_cause.model import Cancelled, Model, WrongAnswer
from root_cause.rewrite import NewText
from root_cause.rules import Proposal, Review
from root_cause.tests.openai_server import KEY, USAGE, OpenAIServer, answered, message, schema_problems, text
from root_cause.tests.samples import CASE, CONFIG_FILE, write_config, write_json, write_run, write_spec
from root_cause.tests.test_graph import INVENTED, cause, proposal, review

GOOD = review()


def configure(**changes) -> settings.LimitedConfig:
    with tempfile.TemporaryDirectory() as folder:
        write_config(Path(folder), provider="openai", model="gpt-6.2-sol", **changes)
        return settings.load("root-cause", Path(folder) / "config.toml")


class OpenAITest(unittest.TestCase):
    def serve(self, *answers) -> OpenAIServer:
        self.server = OpenAIServer(*answers)
        self.addCleanup(self.server.close)
        return self.server

    def model(self, *answers, budget=2.0, seconds=20, config=None) -> Model:
        config = config or configure()
        return Model(config, budget, seconds, self.connection(config, *answers))

    def connection(self, config, *answers, key=KEY) -> LangChain:
        connection = LangChain(config, key)
        connection.more = {"base_url": self.serve(*answers).address}
        return connection

    def ask(self, model, request="evidence"):
        return model.ask("instructions", request, Review)

    def cancelled(self, *answers, **options) -> tuple[Model, str]:
        model = self.model(*answers, **options)
        with self.assertRaises(Cancelled) as caught:
            self.ask(model)
        self.assertNotIn("planted", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)
        # Nothing is tried a second time.
        self.assertLessEqual(len(self.server.requests), 1)
        return model, str(caught.exception)

    def test_only_the_claude_sign_in_has_a_connection_of_its_own(self):
        self.assertIsInstance(connect(settings.load("root-cause", CONFIG_FILE)), Claude)
        self.assertIsInstance(connect(configure()), LangChain)

    def test_returns_the_checked_answer_and_its_calculated_cost(self):
        model = self.model(answered(GOOD))
        self.assertEqual(self.ask(model).doubts, GOOD["doubts"])
        # By hand: 1,000 x $2 / 1,000,000 + 200 x $10 / 1,000,000.
        self.assertAlmostEqual(model.spent, 0.004)
        self.assertEqual((model.calls[0]["model"], self.server.problems), ("gpt-6.2-sol", []))

    def test_tokens_from_the_cache_are_counted_once_and_at_the_full_price(self):
        model = self.model(answered(GOOD, usage={**USAGE, "input_tokens_details": {"cached_tokens": 400, "cache_write_tokens": 0}}))
        self.ask(model)
        self.assertAlmostEqual(model.spent, 0.004)
        self.assertEqual(model.calls[0]["tokens"], {"input_tokens": 600, "cache_read_input_tokens": 400, "cache_creation_input_tokens": 0, "output_tokens": 200})

    def test_sends_the_thinking_level_only_if_the_file_names_one(self):
        self.ask(self.model(answered(GOOD)))
        self.assertNotIn("reasoning", self.server.requests[0])
        self.ask(self.model(answered(GOOD), config=configure(thinking="high")))
        self.assertEqual((self.server.requests[0]["reasoning"], self.server.problems), ({"effort": "high"}, []))

    def test_sends_any_text_and_no_tools(self):
        self.ask(self.model(answered(GOOD)), "ü→\n" * 20_000)
        self.assertEqual((self.server.requests[0]["input"][1]["content"], self.server.problems), ("ü→\n" * 20_000, []))
        self.assertNotIn("tools", self.server.requests[0])

    def test_a_wrong_form_uses_a_round_and_costs_money(self):
        for value in ("no JSON", "", {"disproved": 1}, {**GOOD, "more": 1}, []):
            with self.subTest(value):
                model = self.model(answered(value))
                with self.assertRaises(WrongAnswer):
                    self.ask(model)
                self.assertAlmostEqual(model.spent, 0.004)

    def test_an_answer_that_cannot_be_used_ends_the_run_and_costs_money(self):
        cases = {
            "refusal": {"output": [message({"type": "refusal", "refusal": "No"})]},
            "incomplete": {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}},
            "another model": {"model": "gpt-6.2-luna"},
            "a tool": {"output": [{"type": "function_call", "name": "x", "arguments": "{}", "call_id": "c", "id": "i"}, message(text(GOOD))]},
            "web_search_call": {"output": [{"type": "web_search_call", "id": "w", "status": "completed"}, message(text(GOOD))]},
        }
        for reason, change in cases.items():
            with self.subTest(reason):
                model, why = self.cancelled(answered(GOOD, **change))
                self.assertIn(reason, why)
                self.assertAlmostEqual(model.spent, 0.004)
        # An error in the answer: its text holds the key, so only the type is named.
        self.assertIn("gave no answer", self.cancelled(answered(GOOD, status="failed", error={"code": "server_error", "message": KEY}))[1])

    def test_a_dated_version_of_the_model_is_the_same_model(self):
        model = self.model(answered(GOOD, model="gpt-6.2-sol-2026-11-05"))
        self.ask(model)
        self.assertEqual(model.calls[0]["model"], "gpt-6.2-sol-2026-11-05")

    def test_an_unknown_cost_ends_the_run(self):
        details = USAGE["input_tokens_details"]
        for usage in (None, {**USAGE, "total_tokens": 1500}, {**USAGE, "input_tokens_details": {**details, "cache_write_tokens": 5}}, {**USAGE, "input_tokens_details": {**details, "cached_tokens": 5000}},
                      {**USAGE, "input_tokens": 272_001, "total_tokens": 272_201}):  # fmt: skip
            with self.subTest(usage):
                model, why = self.cancelled(answered(GOOD, usage=usage))
                self.assertIn("not known", why)
                self.assertIsNone(model.calls[0]["costUsd"])

    def test_an_error_names_only_type_and_status(self):
        body = {"error": {"message": f"Incorrect API key provided: {KEY}", "type": "x", "code": "invalid_api_key"}}
        for status in (400, 401, 429, 500, 503):
            with self.subTest(status):
                self.assertRegex(self.cancelled((status, body, {}))[1], rf"openai gave no answer: \w+, status {status}$")
        for body in (b"no JSON", [], {"error": KEY}, {"error": {"code": KEY}}, {"error": {"code": None}}):
            with self.subTest(body):
                self.assertIn("status 500", self.cancelled((500, body, {}))[1])

    def test_a_redirect_to_another_site_gets_no_key(self):
        # The proxy refuses the other site anyway.
        for status in (307, 308):
            with self.subTest(status):
                other = OpenAIServer(answered(GOOD))
                self.addCleanup(other.close)
                model = self.model((status, {}, {"Location": f"{other.address}/responses"}))
                try:
                    self.ask(model)
                except Cancelled as reason:
                    self.assertNotIn("planted", str(reason))
                if other.requests:
                    self.assertIn("wrong headers", other.problems)

    def test_an_answer_that_is_no_response_ends_the_run(self):
        def ends(handler):
            handler.close_connection = True

        for answer in (b"no JSON", [], ends):
            with self.subTest(answer):
                self.cancelled((200, answer, {}) if isinstance(answer, bytes) else answer)

    def test_an_answer_with_the_key_is_not_kept(self):
        self.assertIn("key", self.cancelled(answered({**GOOD, "reason": KEY}))[1])

    def test_nothing_that_listens_ends_the_run(self):
        model = self.model()
        self.server.close()
        with self.assertRaisesRegex(Cancelled, "gave no answer"):
            self.ask(model)

    def test_a_key_that_cannot_be_sent_is_not_shown(self):
        config = configure()
        with self.assertRaises(Cancelled) as caught:
            self.ask(Model(config, 2.0, 20, self.connection(config, key="planted\nkey")))
        self.assertNotIn("planted", str(caught.exception))

    def test_the_time_limit_also_ends_an_answer_that_drips(self):
        def drips(handler):
            handler.send_response(200)
            handler.send_header("Content-Length", "1000")
            handler.end_headers()
            for _ in range(40):
                try:
                    handler.wfile.write(b" ")
                    time.sleep(0.1)
                except OSError:
                    return

        started = time.monotonic()
        self.assertIn("time limit", self.cancelled(drips, seconds=1)[1])
        self.assertLess(time.monotonic() - started, 3)

    # The cost limit

    def test_the_size_of_an_answer_is_what_the_rest_can_pay(self):
        self.ask(self.model(answered(GOOD), budget=0.05))
        size = self.server.requests[0]["max_output_tokens"]
        # Even if every byte of the request was a token, both together stay in the limit.
        sent = len(json.dumps(self.server.requests[0], ensure_ascii=False).encode())
        self.assertLessEqual(sent * 2 / 1e6 + size * 10 / 1e6, 0.0501)
        self.assertGreater(size, 4000)
        self.ask(self.model(answered(GOOD), budget=100))
        self.assertEqual(self.server.requests[0]["max_output_tokens"], 128_000)

    def test_sends_nothing_that_the_rest_cannot_pay_or_that_is_too_long(self):
        for request, options in (("x" * 20_000, {"budget": 0.02}), ("x" * 272_001, {})):
            with self.subTest(options):
                model = self.model(answered(GOOD), **options)
                with self.assertRaisesRegex(Cancelled, "limit|too long"):
                    self.ask(model, request)
                self.assertEqual(self.server.requests, [])

    def test_the_form_of_every_answer_keeps_the_rules(self):
        for form in (Proposal, Review, Overview, SameCause, NewText):
            with self.subTest(form.__name__):
                self.assertEqual(schema_problems(form.model_json_schema()), [])

    def test_a_package_that_is_missing_is_named(self):
        with mock.patch("langchain.chat_models.init_chat_model", side_effect=ImportError(KEY)):
            self.assertIn("package for openai is not installed", self.cancelled()[1])

    def test_a_provider_that_the_program_names_nowhere(self):
        # Only entries in the file. LangChain's own part for it is played by the stand-in.
        real, made = chat_models.init_chat_model, []

        def make(model, *, model_provider, **options):
            made.append((model, model_provider))
            return real(model, model_provider="openai", use_responses_api=True, store=False, prompt_cache_options={"mode": "explicit"}, **options)

        entry = '\n[providers.some_new_one]\nsite = "api.some-new.example"\nenv = "SOME_NEW_API_KEY"\n'
        with mock.patch.object(chat_models, "init_chat_model", make):
            code, result, report = self.analyse(answered(proposal()), answered(GOOD), provider="some_new_one", more=entry)
        self.assertEqual((code, result["result"], result["ai"]["provider"], set(made)), (0, "finished", "some_new_one", {("gpt-6.2-sol", "some_new_one")}))
        self.assertIn("Provider: some_new_one", report)

    # Complete runs

    def evidence(self, more="", **changes):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        runs = Path(temporary.name)
        folder, output = write_run(runs / "20260101-100000-a" / "evidence"), runs / "20260101-100000-a" / "output"
        write_config(folder, **{"provider": "openai", "model": "gpt-6.2-sol", **changes})
        with (folder / "config.toml").open("a", encoding="utf-8") as file:
            file.write(more)
        output.mkdir()
        return runs, folder, output

    def analyse(self, *answers, **changes):
        runs, folder, output = self.evidence(**changes)
        write_spec(folder)
        self.serve(*answers)
        with self.server.used():
            code = graph.main(["--case", CASE, "--finding", "F-001", "--evidence", str(folder), "--output", str(output)])
        self.assertEqual(self.server.problems, [])
        for path in output.rglob("*"):
            if path.is_file():
                self.assertNotIn(KEY, path.read_text(encoding="utf-8"), path.name)
        return code, json.loads((output / "result.json").read_text(encoding="utf-8")), stats.report(runs)

    def test_a_complete_analysis(self):
        # An invented quote costs a round, as with every provider.
        code, result, report = self.analyse(answered(proposal(cause(quotes=[INVENTED]))), answered(proposal()), answered(GOOD))
        self.assertEqual((code, result["result"], result["causes"][0]["route"]), (0, "finished", "product-defect"))
        self.assertEqual((result["ai"]["calls"], result["ai"]["rounds"], result["ai"]["costUsd"]), (3, 2, 0.012))
        self.assertIn("Provider: openai. Thinking level: default. Cost: calculated", report)

    def test_an_analysis_ends_at_its_cost_limit(self):
        expensive = {**USAGE, "output_tokens": 30_000}
        code, result, report = self.analyse(answered(proposal(cause(quotes=[INVENTED])), usage=expensive), usd_per_analysis=0.5)
        self.assertEqual((code, result["result"], len(self.server.requests)), (1, "cancelled", 1))
        self.assertIn("cost limit", result["reason"])
        self.assertIn("$0.30", report)

    def test_a_run_with_several_failures_ends_at_its_cost_limit(self):
        _, folder, output = self.evidence(usd_per_run=0.5)
        path = folder / "outcomes.json"
        outcomes = json.loads(path.read_text(encoding="utf-8"))
        health, first = outcomes["tests"]
        cases = ("TC-001", "TC-002")
        write_json(path, {**outcomes, "tests": [{**health, "outcome": "passed"}, *({**first, "id": case} for case in cases)]})
        for case in cases:
            (folder / "specs" / case).mkdir(parents=True)
            write_spec(folder / "specs" / case)
        self.serve(answered({"groups": []}, usage={**USAGE, "output_tokens": 30_000}))
        with self.server.used():
            code = group.main(["--cases", *cases, "--finding", "F-001", "--evidence", str(folder), "--output", str(output)])
        result = json.loads((output / "result.json").read_text(encoding="utf-8"))
        self.assertEqual((code, result["result"], len(self.server.requests), result["ai"]["costFrom"]), (1, "incomplete", 1, "calculated"))
        self.assertEqual({test["result"] for test in result["tests"].values()}, {"not analysed"})


if __name__ == "__main__":
    unittest.main()
