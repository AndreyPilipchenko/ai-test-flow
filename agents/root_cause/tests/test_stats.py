import json
import tempfile
import unittest
from pathlib import Path

from root_cause import group, stats
from root_cause.graph import main
from root_cause.model import Cancelled, WrongAnswer
from root_cause.tests.samples import write_json, write_run, write_spec
from root_cause.tests.test_graph import AGAINST, CASE, INVENTED, FakeModel, cause, proposal, review

TOKENS = {"input_tokens": 6, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 30, "output_tokens": 20}


class CountingModel(FakeModel):
    """Every call has other numbers, so that a mixed-up sum is noticed."""

    @property
    def spent(self):
        return sum(call["costUsd"] or 0 for call in self.calls)

    def ask(self, *arguments):
        try:
            return super().ask(*arguments)
        finally:
            number = len(self.calls)
            self.calls[-1] = {"seconds": number + 0.5, "costUsd": number / 10, "tokens": TOKENS}


class StatsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.runs = Path(temporary.name)

    def analyse(self, *answers, name="20260101-100000-a", finding="F-001", plain=False):
        """One analysis, as start.py stores it."""
        evidence, output = self.runs / name / "evidence", self.runs / name / "output"
        write_run(evidence)
        write_spec(evidence)
        output.mkdir()
        main(["--case", CASE, "--finding", finding, "--evidence", str(evidence), "--output", str(output), *(["--plain"] if plain else [])], CountingModel(*answers))
        return output

    def group(self, *answers, cases=("TC-001", "TC-002"), name="20260102-100000-b"):
        """Several failures, as the watcher stores them."""
        evidence, output = self.runs / name / "evidence", self.runs / name / "output"
        write_run(evidence)
        outcomes = json.loads((evidence / "outcomes.json").read_text(encoding="utf-8"))
        health, first = outcomes["tests"]
        write_json(evidence / "outcomes.json", {**outcomes, "tests": [{**health, "outcome": "passed"}, *({**first, "id": case} for case in cases)]})
        for case in cases:
            (evidence / "specs" / case).mkdir(parents=True)
            write_spec(evidence / "specs" / case)
        output.mkdir()
        shared = list(answers)

        def make(budget, seconds):
            model = CountingModel()
            model.answers = shared
            model.budget = budget
            return model

        group.main(["--cases", *cases, "--finding", "F-003", "--evidence", str(evidence), "--output", str(output)], make)
        return output

    def answer(self, output, **line):
        with (output / "run.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps({"at": "2026-01-02T12:00:00+00:00", "step": "answer", "round": 0, **line}) + "\n")

    def end(self, output) -> dict:
        lines = [json.loads(line) for line in (output / "run.jsonl").read_text(encoding="utf-8").splitlines()]
        return next(line for line in lines if line["step"] == "end")

    # SC-011: the numbers agree with the record

    def test_a_finished_analysis_agrees_with_its_record(self):
        output = self.analyse(proposal(searches=["Email"]), review(True, [AGAINST]), proposal(cause("environment")), review())
        found, ai = stats.calculate(output), self.end(output)["ai"]
        self.assertEqual((found["result"], found["leading"]), ("finished", "environment, probable"))
        self.assertEqual((found["rounds"], found["calls"], round(found["costUsd"], 4)), (ai["rounds"], ai["calls"], ai["costUsd"]))
        self.assertEqual((found["rounds"], found["calls"], round(found["costUsd"], 4), found["seconds"]), (2, 4, 1.0, ai["durationSeconds"]))
        self.assertEqual([(step["step"], step["round"], step["seconds"], step["costUsd"]) for step in found["steps"]],
                         [("propose", 1, 1.5, 0.1), ("disprove", 1, 2.5, 0.2), ("propose", 2, 3.5, 0.3), ("disprove", 2, 4.5, 0.4)])  # fmt: skip
        self.assertEqual(found["tokens"], {"input": 4 * 136, "cached": 4 * 30, "output": 4 * 20})
        self.assertEqual((found["searches"], found["model"], found["instructions"]), (1, ai["model"], ai["instructions"]))
        self.assertEqual((found["left"]["rounds"], round(found["left"]["costUsd"], 4)), (1, 1.0))
        self.assertAlmostEqual(found["left"]["seconds"], 900 - ai["durationSeconds"])
        draft = json.loads((output / "draft" / "finding.json").read_text(encoding="utf-8"))
        self.assertEqual(found["notRead"], sum(draft["notRead"].values()))

    def test_names_provider_and_thinking_level_and_where_the_cost_comes_from(self):
        output = self.analyse(proposal(), review())
        text = stats.report(self.runs)
        self.assertIn("Provider: claude-code. Thinking level: default. Cost: reported", text)
        self.assertIn("Left of the limits: 2 of 3 rounds, 15.0 of 15.0 minutes, $1.70 of $2.00", text)
        # A record from before the configuration file.
        lines = [json.loads(line) for line in (output / "run.jsonl").read_text(encoding="utf-8").splitlines()]
        for name in ("provider", "thinking", "costFrom"):
            del lines[-1]["ai"][name]
        (output / "run.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
        self.assertIn("Provider: not recorded. Thinking level: not recorded. Cost: not recorded", stats.report(self.runs))

    def test_a_cancelled_analysis_agrees_with_its_record(self):
        output = self.analyse(proposal(cause(quotes=[INVENTED])), Cancelled("The cost limit is reached"))
        found, ai = stats.calculate(output), self.end(output)["ai"]
        self.assertEqual((found["result"], found["reason"], found["leading"]), ("cancelled", "The cost limit is reached", None))
        self.assertEqual((found["rounds"], found["calls"], round(found["costUsd"], 4)), (2, ai["calls"], ai["costUsd"]))
        self.assertIsNone(found["notRead"])

    def test_an_unknown_cause_agrees_with_its_record(self):
        output = self.analyse(*[proposal(cause(quotes=[INVENTED]))] * 3)
        found = stats.calculate(output)
        self.assertEqual((found["result"], found["leading"], found["rounds"], found["left"]["rounds"]), ("unknown", "unknown, probable", 3, 0))

    def test_says_why_answers_were_sent_back(self):
        output = self.analyse(WrongAnswer("bad format"), proposal(cause(quotes=[INVENTED])), proposal(), review(True, [AGAINST]))
        reasons = stats.calculate(output)["sentBack"]
        self.assertEqual([reason.split(":")[0] for reason in reasons], ["Round 1", "Round 2", "Round 3"])
        for text, reason in zip(("bad format", "this never happened", "It is something else"), reasons, strict=True):
            self.assertIn(text, reason)

    # Records that are not complete

    def test_a_record_from_before_the_statistics_says_what_it_does_not_know(self):
        output = self.analyse(proposal(), review())
        lines = [json.loads(line) for line in (output / "run.jsonl").read_text(encoding="utf-8").splitlines()]
        for line in lines:
            for name in ("searches", "limits"):
                line.pop(name, None)
        (output / "run.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
        found = stats.calculate(output)
        self.assertEqual((found["searches"], found["left"]), (None, {}))
        self.assertIn("Extra searches: not recorded", stats.report(self.runs))

    def test_a_stopped_analysis_has_what_was_written_until_then(self):
        output = self.runs / "20260101-100000-a" / "output"
        output.mkdir(parents=True)
        call = {"at": "2026-01-01T10:00:00+00:00", "step": "propose", "round": 1, "result": "Cancelled: stopped", "seconds": 3.0, "costUsd": None, "tokens": None}
        ends = {"not finished": '{"at": "2026-', "cancelled": json.dumps({"step": "end", "result": "cancelled", "reason": "The time limit is reached"}) + "\n"}
        for result, end in ends.items():
            with self.subTest(result):
                (output / "run.jsonl").write_text(json.dumps(call) + "\n" + end, encoding="utf-8")
                found = stats.calculate(output)
                self.assertEqual((found["result"], found["calls"], found["seconds"], found["costUsd"], found["unknownCosts"]), (result, 1, 3.0, 0, 1))
                self.assertIn("at least $0.00", stats.report(self.runs))

    def test_a_plain_request_for_comparison_has_statistics_too(self):
        output = self.analyse(proposal(), plain=True)
        self.assertEqual((stats.calculate(output)["result"], stats.calculate(output)["calls"]), ("plain", 1))
        self.assertIn("Result: plain", stats.report(self.runs))

    # FR-041 and FR-042: several failures, and the owner's decisions

    def several(self):
        same = {"finding": "F-003", "quote": "Error: wrong sender", "reason": "Same"}
        return self.group({"groups": []}, proposal(), review(), same, Cancelled("The cost limit is reached"), cases=("TC-001", "TC-002", "TC-003"))

    def test_several_failures_count_their_tests(self):
        output = self.several()
        found = stats.calculate(output)
        self.assertEqual(found["tests"], {"analysed": 1, "same cause": 1, "not analysed": 1})
        self.assertEqual((found["calls"], round(found["costUsd"], 4)), (self.end(output)["ai"]["calls"], self.end(output)["ai"]["costUsd"]))
        self.assertEqual(found["tokens"]["output"], found["calls"] * 20)
        self.assertEqual(round(found["left"]["costUsd"], 4), round(6 - found["costUsd"], 4))
        text = stats.report(self.runs)
        for part in ("same-cause:", "1 with a full analysis, 1 with the same cause, 1 not analysed", "The cost limit is reached", "F-003 (TC-001, TC-002)"):
            self.assertIn(part, text)

    def test_shows_the_decisions_of_the_owner(self):
        output = self.several()
        self.answer(output, result="investigate", message="x")
        self.answer(output, result="keep-private", finding="F-003", message="y", done=True)
        self.answer(output, result="continue", finding="F-004", message="z", done=False)
        text = stats.report(self.runs, "F-003")
        self.assertIn("Investigate", text)
        self.assertIn("Cancel (F-003)", text)
        self.assertNotIn("Continue", text)
        self.assertIn("Continue, not carried out", stats.report(self.runs))

    # Which analysis

    def test_finds_the_last_analysis_or_the_newest_of_a_finding(self):
        self.analyse(proposal(cause("environment")), review(), name="20260101-100000-z")
        self.analyse(proposal(cause("test-defect")), review(), name="20260101-110000-a")
        self.group(proposal(), review(), cases=("TC-001",))
        self.assertIn("F-003", stats.report(self.runs))
        self.assertIn("test defect", stats.report(self.runs, "F-001").lower())
        self.assertIsNone(stats.report(self.runs, "F-009"))

    def test_nothing_stored(self):
        self.assertIsNone(stats.report(self.runs))
        self.assertIsNone(stats.report(self.runs / "missing"))
        (self.runs / "inbox").mkdir()
        (self.runs / "20260101-100000-a" / "evidence").mkdir(parents=True)
        self.assertIsNone(stats.report(self.runs))


if __name__ == "__main__":
    unittest.main()
