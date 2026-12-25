import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from root_cause.evidence import Evidence
from root_cause.rules import Cause, Proposal, Quote, check_cause, prove
from root_cause.tests.samples import CASE, DOWN, write_run, write_spec

GOOD = Quote(file="logs/app.log", quote="PG::ConnectionBad", supports=True)
AGAINST = Quote(file="logs/app.log", quote="Email sent to customer", supports=False)
ROUTES = ("product-defect", "test-defect", "flaky", "environment", "requirement-changed", "unknown")
PASSED = {"outcome": "passed"}


class RulesTest(unittest.TestCase):
    def evidence(self, second=None, **first):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name) / "evidence"
        write_run(folder, **first)
        write_spec(folder)
        if second is not None:
            write_run(folder / "second", **second)
        return Evidence(folder, CASE)

    def cause(self, route="environment", evidence=(GOOD,)):
        return Cause(route=route, summary="Something broke", evidence=list(evidence), check="Run it again")

    def test_the_format_allows_only_known_types_and_one_to_three_causes(self):
        with self.assertRaises(ValidationError):
            self.cause("passed")
        for count in (0, 4):
            with self.assertRaises(ValidationError):
                Proposal(causes=[self.cause()] * count, searches=[])

    def test_accepts_real_quotes_and_adds_their_line(self):
        checked, problems = check_cause(self.cause(evidence=(GOOD, AGAINST)), self.evidence())
        self.assertEqual(problems, [])
        self.assertEqual([quote["line"] for quote in checked["evidence"]], [4, 3])

    def test_sends_back_invented_quotes_and_missing_support(self):
        invented = Quote(file="logs/app.log", quote="this never happened", supports=False)
        for quotes in ((GOOD, invented), (AGAINST,), ()):
            with self.subTest(quotes):
                self.assertTrue(check_cause(self.cause(evidence=quotes), self.evidence())[1])

    def test_a_product_defect_needs_a_failed_check_on_a_healthy_application(self):
        self.assertEqual(check_cause(self.cause("product-defect"), self.evidence())[1], [])
        proving = {**PASSED, "version": "v2"}
        for first in ({"outcome": "timeout"}, {"outcome": "error"}, {"diagnostics": DOWN}, {"diagnostics": None}, {"outcomes": False}):
            with self.subTest(first):
                self.assertTrue(check_cause(self.cause("product-defect"), self.evidence(second=proving, **first))[1])
                self.assertEqual(check_cause(self.cause("environment"), self.evidence(**first))[1], [])

    # What a second run proves: the first run, the second run, and the only cause it can confirm.
    PROOFS = (
        ({}, {**PASSED, "version": "v2"}, "product-defect"),
        ({}, {**PASSED, "commit": "b" * 40}, "test-defect"),
        ({"diagnostics": DOWN}, PASSED, "environment"),
        ({"outcome": "blocked", "diagnostics": None, "health": "failed"}, PASSED, "environment"),
        ({}, PASSED, "flaky"),
    )

    def test_each_row_confirms_only_its_own_cause(self):
        for first, second, proven in self.PROOFS:
            evidence = self.evidence(second=second, **first)
            for route in ROUTES:
                with self.subTest(proven=proven, route=route):
                    proof, reason = prove(route, evidence)
                    self.assertEqual(proof is not None, route == proven)
                    self.assertNotEqual(proof is None, reason is None)
            proof, _ = prove(proven, evidence)
            self.assertEqual(proof["evidence"][0]["file"], "second/outcomes.json")

    def test_one_broken_condition_leaves_every_cause_probable(self):
        broken = (
            {"outcome": "failed"}, {"case": "TC-002"}, {"fingerprint": "87654321"}, {"health": "failed"},
            {"outcomes": False}, {"version": "v2", "commit": "b" * 40},
        )  # fmt: skip
        for first, second, proven in self.PROOFS:
            for change in broken:
                with self.subTest(proven=proven, change=change):
                    proof, reason = prove(proven, self.evidence(second={**second, **change}, **first))
                    self.assertIsNone(proof)
                    self.assertTrue(reason)

    def test_no_second_run_and_missing_facts_prove_nothing(self):
        for route in ROUTES:
            self.assertIsNone(prove(route, self.evidence())[0])
            self.assertIsNone(prove(route, self.evidence(second=PASSED, outcomes=False))[0])
        same_unknown = self.evidence(second={**PASSED, "commit": None}, commit=None)
        self.assertIsNone(prove("flaky", same_unknown)[0])


if __name__ == "__main__":
    unittest.main()
