import json
import tempfile
import unittest
from pathlib import Path

from root_cause import group
from root_cause.model import Cancelled, WrongAnswer
from root_cause.tests.samples import DOWN, HEALTHY, write_config, write_json, write_run, write_spec
from root_cause.tests.test_graph import FakeModel, cause, proposal, review

SHARED = "Error: the server answered 500"
KNOWN = {"finding": "F-001", "case": "TC-009", "version": "v1", "route": "product-defect", "summary": "An old bug", "errors": [SHARED]}


def error(case):
    return f'{SHARED}\n\nReceived: "text of {case}"'


def groups(*names):
    return {"groups": [list(name) for name in names]}


def same(finding=None, quote=SHARED, reason="The same answer of the server"):
    return {"finding": finding, "quote": quote, "reason": reason}


class GroupTest(unittest.TestCase):
    def setUp(self):
        self.answers = [groups(["TC-001", "TC-002", "TC-003"])]

    def go(self, *answers, cases=("TC-001", "TC-002", "TC-003"), known=(), change=None, second=None, config=None):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        evidence, self.output = Path(temporary.name) / "evidence", Path(temporary.name) / "output"
        write_run(evidence)
        write_config(evidence, **(config or {}))
        path = evidence / "outcomes.json"
        outcomes = json.loads(path.read_text(encoding="utf-8"))
        health, first = outcomes["tests"]
        tests = {case: {**first, "id": case, "title": f"{case}: a title", "errors": [error(case)], **(change or {}).get(case, {})} for case in cases}
        write_json(path, {**outcomes, "tests": [{**health, "outcome": "passed"}, *tests.values()]})
        write_json(evidence / "known.json", list(known))
        for case in cases:
            (evidence / "specs" / case).mkdir(parents=True)
            write_spec(evidence / "specs" / case)
        self.output.mkdir()
        self.models, self.budgets, shared = [], [], [*self.answers, *answers]

        def make(budget, seconds):
            model = FakeModel()
            model.answers = shared
            self.models.append(model)
            self.budgets.append(budget)
            return model

        options = ["--cases", *cases, "--finding", "F-003", "--evidence", str(evidence), "--output", str(self.output)]
        self.code = group.main(options, make)
        self.left = shared
        self.result = json.loads((self.output / "result.json").read_text(encoding="utf-8"))
        return {case: (test["result"], test.get("finding")) for case, test in self.result.get("tests", {}).items()}

    @property
    def requests(self):
        return [request for model in self.models for request in model.requests]

    def drafts(self):
        return {path.parent.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in self.output.glob("F-*/draft/finding.json")}

    def test_one_cause_for_five_tests_gets_one_analysis(self):
        cases = [f"TC-00{number}" for number in range(1, 6)]
        self.answers = [groups(cases)]
        tests = self.go(proposal(), review(), *[same("F-003")] * 4, cases=cases)
        self.assertEqual(tests, {"TC-001": ("analysed", "F-003"), **dict.fromkeys(cases[1:], ("same cause", "F-003"))})
        self.assertEqual((self.code, self.result["result"], list(self.drafts()), self.left), (0, "finished", ["F-003"], []))
        self.assertEqual(self.result["ai"]["calls"], 7)

    def test_two_causes_mixed_get_a_finding_each(self):
        cases = [f"TC-00{number}" for number in range(1, 6)]
        self.answers = [groups(["TC-001", "TC-003"], ["TC-002", "TC-004", "TC-005"])]
        # One test of each group comes first: TC-001, TC-002, TC-003, TC-004, TC-005.
        answers = (proposal(), review(), same(), proposal(), review(), same("F-003"), same("F-004"), same("F-004"))
        tests = self.go(*answers, cases=cases)
        self.assertEqual({case: finding for case, (_, finding) in tests.items()},
                         {"TC-001": "F-003", "TC-002": "F-004", "TC-003": "F-003", "TC-004": "F-004", "TC-005": "F-004"})  # fmt: skip
        self.assertEqual({name: draft["case"] for name, draft in self.drafts().items()}, {"F-003": "TC-001", "F-004": "TC-002"})

    def test_the_overview_only_sets_the_order(self):
        # A test it forgets is not lost, and one it invents or repeats is not analysed.
        self.answers = [groups(["TC-003", "TC-777"], ["TC-003", "TC-002"])]
        tests = self.go(*[proposal(), review(), same(), proposal(), review(), same(), proposal(), review()])
        self.assertEqual(list(tests), ["TC-003", "TC-002", "TC-001"])
        self.assertEqual({result for result, _ in tests.values()}, {"analysed"})

    def test_a_failed_overview_changes_nothing(self):
        self.answers = [WrongAnswer("bad format")]
        tests = self.go(proposal(), review(), same("F-003"), same("F-003"))
        self.assertEqual(list(tests), ["TC-001", "TC-002", "TC-003"])

    def test_a_claim_without_a_quote_from_its_own_failure_does_not_count(self):
        wrong = (
            "this never happened", 'Received: "text of TC-001"', "Error: th", "TC-002: a title", "PG::ConnectionBad", "",
        )  # fmt: skip
        self.answers = [groups(["TC-001", "TC-002"])]
        for quote in wrong:
            with self.subTest(quote):
                tests = self.go(proposal(), review(), same("F-003", quote), proposal(), review(), cases=("TC-001", "TC-002"))
                self.assertEqual(tests["TC-002"], ("analysed", "F-004"))

    def test_a_quote_of_a_test_further_down_in_the_results_does_not_count(self):
        self.answers = [groups(["TC-002", "TC-001"])]
        tests = self.go(proposal(), review(), same("F-003", 'Received: "text of TC-002"'), proposal(), review(), cases=("TC-001", "TC-002"))
        self.assertEqual(tests["TC-001"], ("analysed", "F-004"))

    def test_a_claim_needs_a_finding_that_was_offered(self):
        self.answers = [groups(["TC-001", "TC-002"])]
        for answer in (same("F-099"), WrongAnswer("bad format")):
            with self.subTest(answer):
                tests = self.go(proposal(), review(), answer, proposal(), review(), cases=("TC-001", "TC-002"))
                self.assertEqual(tests["TC-002"], ("analysed", "F-004"))

    def test_the_quote_is_stored_with_its_line_in_the_own_result(self):
        self.answers = [groups(["TC-001", "TC-002"])]
        self.go(proposal(), review(), same("F-003"), cases=("TC-001", "TC-002"))
        skipped = self.result["tests"]["TC-002"]
        lines = (self.output.parent / "evidence" / "outcomes.json").read_text(encoding="utf-8").splitlines()
        self.assertEqual((skipped["file"], skipped["quote"]), ("outcomes.json", SHARED))
        self.assertIn("text of TC-002", lines[skipped["line"] - 1])

    def test_the_finding_names_every_added_test_with_its_quote(self):
        self.go(proposal(), review(), same("F-003"), same("F-003"))
        also = self.drafts()["F-003"]["alsoCases"]
        self.assertEqual([entry["case"] for entry in also], ["TC-002", "TC-003"])
        for entry in also:
            skipped = self.result["tests"][entry["case"]]
            self.assertEqual(entry, {"case": entry["case"], **{key: skipped[key] for key in ("file", "quote", "line")}})

    def test_a_finding_without_other_tests_says_so(self):
        self.answers = []
        self.go(proposal(), review(), cases=("TC-001",))
        self.assertEqual(self.drafts()["F-003"]["alsoCases"], [])

    def test_unknown_is_never_the_cause_of_another_test(self):
        self.answers = [groups(["TC-001", "TC-002"])]
        unknown = proposal(cause("unknown", "Too little evidence"))
        # No question is asked, because there is no cause to compare with.
        tests = self.go(unknown, proposal(), review(), cases=("TC-001", "TC-002"), known=[{**KNOWN, "route": "unknown"}])
        self.assertEqual((tests, self.left), ({"TC-001": ("analysed", "F-003"), "TC-002": ("analysed", "F-004")}, []))

    def test_a_product_defect_does_not_explain_a_timeout_or_an_unhealthy_application(self):
        self.answers = [groups(["TC-001", "TC-002"])]
        for change in ({"outcome": "timeout"}, {"diagnostics": DOWN}):
            with self.subTest(change):
                tests = self.go(proposal(), review(), proposal(cause("environment")), review(), cases=("TC-001", "TC-002"), change={"TC-002": change})
                self.assertEqual((tests["TC-002"], self.left), (("analysed", "F-004"), []))

    def test_a_finding_of_the_same_version_can_explain_a_test(self):
        self.answers = []
        self.assertEqual(self.go(same("F-001"), cases=("TC-001",), known=[KNOWN]), {"TC-001": ("same cause", "F-001")})
        self.assertEqual(self.drafts(), {})
        self.assertIn("An old bug", self.requests[0])
        # Without a finding of this version, no question is asked.
        self.assertEqual(self.go(proposal(), review(), cases=("TC-001",), known=[{**KNOWN, "version": "v2"}]), {"TC-001": ("analysed", "F-003")})
        self.assertEqual(self.left, [])

    def test_the_cost_limit_of_the_run_keeps_what_there_is_and_names_the_rest(self):
        tests = self.go(proposal(), review(), same("F-003"), same("F-003"), config={"usd_per_run": 1.0})
        self.assertEqual(tests, {"TC-001": ("analysed", "F-003"), "TC-002": ("same cause", "F-003"), "TC-003": ("not analysed", None)})
        self.assertEqual((self.code, self.result["result"], self.result["ai"]["costUsd"]), (1, "incomplete", 1.0))
        self.assertIn("cost limit", self.result["tests"]["TC-003"]["reason"])
        self.assertEqual(self.budgets, [1.0, 0.75, 0.25])
        self.assertEqual(list(self.drafts()), ["F-003"])

    def test_each_step_gets_at_most_the_budget_of_one_analysis(self):
        self.go(proposal(), review(), same("F-003"), same("F-003"))
        self.assertEqual(self.budgets, [2.0] * 4)
        self.go(proposal(), review(), same("F-003"), same("F-003"), config={"usd_per_analysis": 1.5})
        self.assertEqual(self.budgets, [1.5] * 4)

    def test_a_cancelled_step_stops_the_run(self):
        tests = self.go(proposal(), review(), same(), proposal(), Cancelled("The time limit is reached"))
        self.assertEqual([result for result, _ in tests.values()], ["analysed", "not analysed", "not analysed"])
        self.assertEqual((self.code, list(self.drafts())), (1, ["F-003"]))
        self.assertEqual(json.loads((self.output / "F-004" / "result.json").read_text(encoding="utf-8"))["result"], "cancelled")
        self.answers = [Cancelled("not signed in")]
        self.assertEqual(set(self.go().values()), {("not analysed", None)})

    def test_refuses_every_wrong_case_before_the_model(self):
        self.assertEqual(self.go(change={"TC-003": {"outcome": "passed"}}), {})
        self.assertEqual((self.code, self.result["result"], self.models), (2, "refused", []))

    def test_an_unexpected_error_leaves_a_record_too(self):
        with self.assertRaises(ZeroDivisionError):
            self.go(ZeroDivisionError("oops"))
        for folder in (self.output, self.output / "F-003"):
            self.assertIn("oops", (folder / "result.json").read_text(encoding="utf-8"))

    def test_the_record_names_the_result_of_each_test(self):
        self.go(proposal(), review(), same("F-003"), same("F-003"))
        lines = [json.loads(line) for line in (self.output / "run.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(line["case"], line["result"]) for line in lines if line["step"] == "test"],
                         [("TC-001", "analysed"), ("TC-002", "same cause"), ("TC-003", "same cause")])  # fmt: skip

    def test_requests_hold_only_what_the_step_needs(self):
        self.go(proposal(), review(), same("F-003"), same("F-003"), change={"TC-001": {"diagnostics": HEALTHY}})
        overview, _, _, compare, _ = self.requests
        for case in ("TC-001", "TC-002", "TC-003"):
            self.assertIn(f"text of {case}", overview)
        self.assertIn("The wrong sender is shown", compare)
        self.assertIn("text of TC-002", compare)
        self.assertNotIn("text of TC-003", compare)
        marks = [request.splitlines()[0] for request in (overview, compare)]
        self.assertNotEqual(*marks)
        self.assertTrue(marks[0].startswith("=== EVIDENCE "))


if __name__ == "__main__":
    unittest.main()
