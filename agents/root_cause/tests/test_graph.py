import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import settings
from root_cause import graph
from root_cause.graph import main
from root_cause.model import Cancelled, WrongAnswer
from root_cause.tests.samples import CASE, CONFIG_FILE, DOWN, write_config, write_run, write_spec

GOOD = {"file": "logs/app.log", "quote": "PG::ConnectionBad", "supports": True}
AGAINST = {"file": "logs/app.log", "quote": "Email sent to customer", "supports": False}
INVENTED = {"file": "logs/app.log", "quote": "this never happened", "supports": True}


def cause(route="product-defect", summary="The wrong sender is shown", quotes=(GOOD,)):
    return {"route": route, "summary": summary, "evidence": list(quotes), "check": "Run it on the fixed version"}


def proposal(*causes, searches=()):
    return {"causes": list(causes) or [cause()], "searches": list(searches)}


def review(disproved=False, quotes=(), doubts=("The template is not shown",)):
    return {"disproved": disproved, "reason": "It is something else", "quotes": list(quotes), "doubts": list(doubts)}


class FakeModel:
    budget, seconds = 2.0, 900
    config = settings.load("root-cause", CONFIG_FILE)

    def __init__(self, *answers):
        self.answers, self.instructions, self.requests, self.calls = list(answers), [], [], []

    @property
    def spent(self):
        return len(self.calls) * 0.25

    def ask(self, instructions, request, answer):
        self.instructions.append(instructions)
        self.requests.append(request)
        self.calls.append({"seconds": 1, "costUsd": 0.25, "tokens": None})
        value = self.answers.pop(0)
        if isinstance(value, BaseException):
            raise value
        # Every format forbids other fields, so a wrong answer for a step cannot pass.
        return answer.model_validate(value)


class GraphTest(unittest.TestCase):
    def run_agent(self, *answers, second=None, plain=False, hint=None, **first):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder, self.output = Path(temporary.name) / "evidence", Path(temporary.name) / "output"
        write_run(folder, **first)
        write_spec(folder)
        if second is not None:
            write_run(folder / "second", **second)
        self.output.mkdir()
        if hint:
            (folder / "hint.json").write_text(json.dumps(hint), encoding="utf-8")
        self.model = FakeModel(*answers)
        options = ["--case", CASE, "--finding", "F-001", "--evidence", str(folder), "--output", str(self.output)]
        self.code = main([*options, *(["--plain"] if plain else [])], self.model)
        self.result = json.loads((self.output / "result.json").read_text(encoding="utf-8"))
        self.record = [json.loads(line) for line in (self.output / "run.jsonl").read_text(encoding="utf-8").splitlines()]
        draft = self.output / "draft" / "finding.json"
        return json.loads(draft.read_text(encoding="utf-8")) if draft.exists() else None

    def test_takes_its_limits_from_the_copy_next_to_the_evidence(self):
        made = []

        def make(config, budget, seconds):
            made.append((config.model, budget, seconds))
            model = FakeModel(proposal(cause(quotes=[INVENTED])))
            model.config = config
            return model

        with tempfile.TemporaryDirectory() as temporary, mock.patch.object(graph, "Model", make):
            folder, output = write_run(Path(temporary) / "evidence"), Path(temporary) / "output"
            write_spec(folder)
            output.mkdir()
            write_config(folder, model="claude-sonnet-5-6", rounds=1, minutes=2, usd_per_analysis=0.5)
            self.assertEqual(main(["--case", CASE, "--finding", "F-001", "--evidence", str(folder), "--output", str(output)]), 0)
            self.assertEqual(made, [("claude-sonnet-5-6", 0.5, 120)])
            result = json.loads((output / "result.json").read_text(encoding="utf-8"))
        self.assertIn("within 1 round.", result["causes"][0]["summary"])
        self.assertEqual((result["ai"]["provider"], result["ai"]["model"], result["ai"]["thinking"], result["ai"]["costFrom"]),
                         ("claude-code", "claude-sonnet-5-6", "default", "reported"))

    def test_a_good_cause_needs_two_calls(self):
        finding = self.run_agent(proposal(), review(quotes=[AGAINST]))
        leading = finding["causes"][0]
        self.assertEqual((leading["route"], leading["confidence"], self.code), ("product-defect", "probable", 0))
        self.assertTrue(leading["nextCheck"])
        self.assertEqual(finding["doubts"], ["The template is not shown"])
        self.assertIn(False, [quote["supports"] for quote in leading["evidence"]])
        self.assertEqual(finding["ai"]["calls"], 2)

    def test_names_the_broken_criteria_or_all_that_the_case_covers(self):
        for summary, expected in (("This breaks AC-1", ["AC-1"]), ("The sender is wrong", ["AC-1", "AC-2"]), ("AC-9 is broken", ["AC-1", "AC-2"])):
            with self.subTest(summary):
                finding = self.run_agent(proposal(cause(summary=summary)), review())
                self.assertEqual((finding["criteria"], finding["status"]), (expected, "open"))

    def test_a_second_run_confirms_only_the_leading_cause(self):
        finding = self.run_agent(proposal(cause(), cause()), review(), second={"outcome": "passed", "version": "v2"})
        self.assertEqual([cause["confidence"] for cause in finding["causes"]], ["confirmed", "probable"])
        self.assertEqual(finding["fixedVersion"], "v2")

    def test_an_intermittent_failure_is_marked_and_gets_more_instructions(self):
        more = "passed in the second run, although nothing changed"
        finding = self.run_agent(proposal(), review(), second={"outcome": "passed"})
        self.assertEqual((finding["intermittent"], finding["causes"][0]["confidence"]), (True, "probable"))
        self.assertNotIn("fixedVersion", finding)
        self.assertEqual([more in text for text in self.model.instructions], [True, True])
        finding = self.run_agent(proposal(), review(), second={"outcome": "passed", "version": "v2"})
        self.assertFalse(finding["intermittent"])
        self.assertEqual([more in text for text in self.model.instructions], [False, False])

    def test_invented_quotes_are_sent_back(self):
        finding = self.run_agent(proposal(cause(quotes=[GOOD, INVENTED])), proposal(), review())
        self.assertIn("this never happened", self.model.requests[1])
        self.assertNotIn("this never happened", json.dumps(finding))
        self.assertEqual(finding["ai"]["rounds"], 2)

    def test_a_note_is_a_hint_and_never_evidence(self):
        note = "It is surely the mail template of the vendor"
        quoted = cause("environment", quotes=[{"file": "hint.json", "quote": note, "supports": True}])
        copied = cause("environment", quotes=[{"file": "logs/app.log", "quote": note, "supports": True}])
        finding = self.run_agent(proposal(quoted), proposal(copied), proposal(), review(), hint={"note": note, "earlier": ["Unknown, probable: No log"]})
        self.assertEqual((finding["causes"][0]["route"], finding["ai"]["rounds"]), ("product-defect", 3))
        self.assertIn(note, self.model.requests[0])
        self.assertIn("No log", self.model.requests[0])
        self.assertIn("not evidence", self.model.instructions[0])
        # The review stays independent of the owner's opinion.
        self.assertNotIn(note, self.model.requests[-1])
        self.assertNotIn(note, json.dumps(finding))

    def test_a_second_cause_with_an_invented_quote_is_dropped(self):
        finding = self.run_agent(proposal(cause(), cause("test-defect", quotes=[INVENTED])), review())
        self.assertEqual([cause["route"] for cause in finding["causes"]], ["product-defect"])

    def test_a_wrong_leading_cause_is_not_replaced_by_the_next_one(self):
        answer = proposal(cause(quotes=[INVENTED]), cause("test-defect"))
        finding = self.run_agent(answer, proposal(cause("environment")), review())
        self.assertEqual([cause["route"] for cause in finding["causes"]], ["environment"])

    def test_a_disproved_cause_does_not_lead(self):
        finding = self.run_agent(proposal(), review(True, [AGAINST]), proposal(cause("environment", "Database down")), review())
        self.assertEqual([cause["route"] for cause in finding["causes"]], ["environment"])
        self.assertIn("Disproved: It is something else", self.model.requests[2])

    def test_disproving_needs_a_real_quote_against_the_claim(self):
        for quotes in ([], [INVENTED], [{**AGAINST, "supports": True}]):
            with self.subTest(quotes):
                finding = self.run_agent(proposal(), review(True, quotes))
                self.assertEqual(finding["causes"][0]["route"], "product-defect")
                self.assertIn("without a real quote", finding["doubts"][-1])

    def test_unknown_after_three_rounds(self):
        wrong = proposal(cause(quotes=[INVENTED]))
        finding = self.run_agent(wrong, proposal(), review(True, [AGAINST]), WrongAnswer("bad format"))
        self.assertEqual([(c["route"], c["confidence"]) for c in finding["causes"]], [("unknown", "probable")])
        self.assertEqual((self.code, self.result["result"], finding["ai"]["rounds"]), (0, "unknown", 3))
        self.assertTrue(finding["causes"][0]["nextCheck"])
        for doubt in ("this never happened", "Disproved", "bad format"):
            self.assertIn(doubt, " ".join(finding["doubts"]))

    def texts(self):
        return {path.name: path.read_text(encoding="utf-8") for path in (self.output / "draft").glob("*.md")}

    def test_an_unknown_cause_gets_a_task_that_says_what_is_known(self):
        unknown = cause("unknown", "The mail server has no log")
        self.run_agent(proposal(), review(True, [AGAINST]), proposal(unknown, cause("environment", "Perhaps the mail server was slow")))
        texts = self.texts()
        self.assertEqual(list(texts), ["task.md"])
        task = texts["task.md"]
        self.assertTrue(task.startswith("# Find out why this fails in Chatwoot v1: The sender is the support address\n\n"))
        for part in ("Test case: TC-001", 'Received: "agent.private@example.test"',
                     "Ruled out:\n- Product defect: The wrong sender is shown Reason: It is something else\n",
                     "Still possible:\n- Environment: Perhaps the mail server was slow\n",
                     "Missing:\n- The mail server has no log\n", "Next check:\nRun it on the fixed version\n"):  # fmt: skip
            self.assertIn(part, task)

    def test_a_task_after_three_rounds_names_every_disproved_cause_once(self):
        self.run_agent(*[proposal(), review(True, [AGAINST])] * 3)
        self.assertEqual(self.texts()["task.md"].count("The wrong sender is shown"), 1)

    def test_a_task_without_disproved_causes_says_so(self):
        self.run_agent(proposal(cause("unknown", "Too little evidence")))
        self.assertIn("Ruled out:\n- Nothing yet\n", self.texts()["task.md"])
        self.assertNotIn("Still possible", self.texts()["task.md"])

    def test_an_unknown_leading_cause_has_no_bug_text_even_with_a_possible_defect(self):
        self.run_agent(proposal(cause("unknown", "Too little evidence"), cause()))
        self.assertEqual(list(self.texts()), ["task.md"])

    def test_a_known_cause_has_no_task(self):
        for route, files in (("product-defect", ["bug.md"]), ("environment", [])):
            self.run_agent(proposal(cause(route)), review())
            self.assertEqual(list(self.texts()), files)

    def test_a_failed_review_uses_the_round(self):
        finding = self.run_agent(*[proposal(), WrongAnswer("bad format")] * 3)
        self.assertEqual(finding["causes"][0]["route"], "unknown")

    def test_unknown_ends_at_once_unless_a_search_found_more(self):
        unknown = cause("unknown", "Too little evidence")
        self.assertEqual(self.run_agent(proposal(unknown, searches=["not there"]))["ai"]["calls"], 1)
        finding = self.run_agent(proposal(unknown, searches=["long before"]), proposal(cause("environment")), review())
        self.assertIn("long before the run", self.model.requests[1])
        self.assertIn("long before the run", self.model.requests[2])
        self.assertEqual(finding["causes"][0]["route"], "environment")

    def test_no_product_defect_when_the_application_is_down(self):
        finding = self.run_agent(*[proposal()] * 3, diagnostics=DOWN)
        self.assertEqual(finding["causes"][0]["route"], "unknown")
        self.assertFalse(finding["application"]["healthy"])

    def test_the_review_does_not_see_other_causes_or_reasoning(self):
        self.run_agent(proposal(cause(), cause("test-defect", "Another idea")), review())
        self.assertIn("The wrong sender is shown", self.model.requests[1])
        self.assertNotIn("Another idea", self.model.requests[1])
        self.assertNotIn("Run it on the fixed version", self.model.requests[1])

    def test_evidence_stands_between_new_random_marks(self):
        self.run_agent(proposal(), review())
        marks = [request.splitlines()[0] for request in self.model.requests]
        self.assertNotEqual(*marks)
        self.assertEqual(self.model.requests[0].count(marks[0]), 2)

    def test_cancelled_leaves_a_record_and_no_draft(self):
        self.assertIsNone(self.run_agent(proposal(), Cancelled("The cost limit is reached")))
        self.assertEqual((self.code, self.result["result"]), (1, "cancelled"))
        self.assertEqual([step["step"] for step in self.record], ["propose", "check", "disprove", "end"])
        self.assertIn("cost limit", self.record[-1]["reason"])
        self.assertEqual(self.record[-1]["ai"]["costUsd"], 0.5)

    def test_an_unexpected_error_leaves_a_record_too(self):
        with self.assertRaises(ZeroDivisionError):
            self.run_agent(ZeroDivisionError("oops"))
        self.assertIn("oops", (self.output / "result.json").read_text(encoding="utf-8"))

    def test_refused_without_a_call(self):
        self.assertIsNone(self.run_agent(outcome="passed"))
        self.assertEqual((self.code, self.model.calls), (2, []))

    def test_plain_is_one_call_without_draft(self):
        self.assertIsNone(self.run_agent(proposal(cause(quotes=[INVENTED])), plain=True))
        self.assertEqual((self.code, len(self.model.calls), len(self.result["wrongQuotes"])), (0, 1, 1))


if __name__ == "__main__":
    unittest.main()
