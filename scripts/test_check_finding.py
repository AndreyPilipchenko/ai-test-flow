import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from check_finding import check_finding

SCRIPT = Path(__file__).with_name("check_finding.py")
HEALTHY = {"healthy": True, "status": 200}
CITE = {"file": "app.log", "quote": "From: agent.private@example.test"}
CAUSE = {
    "route": "product-defect",
    "confidence": "confirmed",
    "summary": "The template prints the sign-in address",
    "evidence": [{**CITE, "supports": True}],
    "proof": {"check": "Same test on the fixed version", "evidence": [CITE]},
}
AI = {"model": "m", "durationSeconds": 1, "costUsd": 0.1, "result": "passed"}
UNPROVEN = {"confidence": "probable", "proof": None}
UNKNOWN = {"route": "unknown", **UNPROVEN}
ALSO = {"case": "TC-002", "file": "outcomes.json", "quote": "Received: 500", "line": 1}


class CheckFinding(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        (self.folder / "evidence").mkdir()
        self.write("secret.txt", "outside the evidence folder")
        self.write("evidence/app.log", "line one\r\nFrom: agent.private@example.test\r\nEnd: größer\r\n")
        self.write("bug.md", "# Title\n\nThe probable cause is known.\n")
        self.outcome("failed")

    def write(self, name, text):
        (self.folder / name).write_bytes(text.encode())

    def remove(self, name):
        (self.folder / name).unlink()

    def outcome(self, value, diagnostics=HEALTHY):
        self.write("evidence/outcomes.json", json.dumps({"version": "v1", "tests": [{"id": "TC-001", "outcome": value, "diagnostics": diagnostics}]}))

    def two_tests(self, **second):
        self.write("evidence/outcomes.json", json.dumps({"version": "v1", "tests": [
            {"id": "TC-001", "outcome": "failed", "diagnostics": HEALTHY, "errors": ['Received: "one"']},
            {"id": "TC-002", "outcome": "failed", "diagnostics": HEALTHY, "errors": ["Error: größer\n\nReceived: 500"], **second},
        ]}))

    def finding(self, change=None, causes=None, **fields):
        causes = [{**CAUSE, **(change or {})}] if causes is None else causes
        return {"id": "F-001", "case": "TC-001", "affectedVersion": "v1", "causes": causes, "ai": AI, **fields}

    def check(self, change=None, causes=None, **fields):
        return "\n".join(check_finding(self.folder, self.finding(change, causes, **fields)))

    def test_accepts_a_proven_cause_with_real_quotes(self):
        self.assertEqual(self.check(), "")
        # A quote may cross a line, whatever the line endings of the file.
        self.assertEqual(self.check({"evidence": [{"file": "app.log", "quote": "example.test\nEnd: größer", "supports": True}]}), "")

    def test_accepts_an_unknown_cause_without_proof(self):
        self.remove("bug.md")
        self.write("task.md", "# Title\n\nText\n")
        self.assertEqual(self.check(UNKNOWN), "")
        # A possible defect behind it changes nothing.
        self.assertEqual(self.check(causes=[{**CAUSE, **UNKNOWN}, {**CAUSE, **UNPROVEN}]), "")

    def test_rejects(self):
        for name, change, expected in (
            ("confirmed without proof", {"proof": None}, "needs a proving check"),
            ("confirmed with an empty proof", {"proof": {"check": "x", "evidence": []}}, "needs a proving check"),
            ("made-up quote", {"evidence": [{"file": "app.log", "quote": "From: someone.else@example.test", "supports": True}]}, "quote not found"),
            ("made-up quote in the proof", {"proof": {"check": "x", "evidence": [{"file": "app.log", "quote": "not in the log"}]}}, "quote not found"),
            ("quote too short to mean anything", {"evidence": [{"file": "app.log", "quote": "line", "supports": True}]}, "too short"),
            ("no quote", {"evidence": [{"file": "app.log", "supports": True}]}, "too short"),
            ("missing file", {"evidence": [{"file": "none.log", "quote": "From: agent.private", "supports": True}]}, "none.log does not exist"),
            ("file outside the evidence folder", {"evidence": [{"file": "../secret.txt", "quote": "outside the evidence", "supports": True}]}, "is outside"),
            ("absolute path", {"evidence": [{"file": str(self.folder / "secret.txt"), "quote": "outside the evidence", "supports": True}]}, "is outside"),
            ("no evidence", {"evidence": []}, "no supporting evidence"),
            ("only contrary evidence", {"evidence": [{**CITE, "supports": False}]}, "no supporting evidence"),
            ("a word instead of true", {"evidence": [{**CITE, "supports": "yes"}]}, "no supporting evidence"),
            ("no summary", {"summary": ""}, "summary is missing"),
            ("unknown route", {"route": "gremlins"}, "route must be"),
            ("flaky, which says what was seen but not why", {"route": "flaky"}, "route must be"),
            ("invented confidence", {"confidence": "certain"}, "confidence must be"),
            ("confirmed unknown", {"route": "unknown"}, "unknown cause cannot be confirmed"),
        ):
            with self.subTest(name):
                self.assertIn(expected, self.check(change))

    def test_accepts_a_probable_product_defect_after_a_failed_assertion_on_a_healthy_app(self):
        self.assertEqual(self.check(UNPROVEN), "")

    def test_any_other_result_is_a_product_defect_only_with_a_proving_check(self):
        for value, diagnostics in (("timeout", HEALTHY), ("error", HEALTHY), ("failed", {"healthy": False, "status": 200}), ("failed", None)):
            with self.subTest(value, diagnostics=diagnostics):
                self.outcome(value, diagnostics)
                self.assertIn("must be proven", self.check(UNPROVEN))
                self.assertEqual(self.check(), "")

    def test_rejects_a_product_defect_when_the_case_passed_or_has_no_result(self):
        self.outcome("passed")
        self.assertIn("did not fail", self.check())
        self.write("evidence/outcomes.json", '{"version":"v1","tests":[]}')
        self.assertIn("did not fail", self.check())
        self.remove("evidence/outcomes.json")
        self.assertIn("did not fail", self.check())

    def test_a_product_defect_needs_a_bug_text_with_a_title(self):
        for text in ("Title without heading\n\ntext", "# Title only\n"):
            self.write("bug.md", text)
            self.assertIn("bug.md", self.check())
        self.remove("bug.md")
        self.assertIn("bug.md", self.check())
        self.assertEqual(self.check({"route": "environment"}), "")

    def test_an_unknown_cause_needs_a_task_text_with_a_title_and_no_bug_text(self):
        self.assertIn("task.md must start", self.check(UNKNOWN))
        self.write("task.md", "# Title only\n")
        self.assertIn("task.md must start", self.check(UNKNOWN))
        self.write("task.md", "# Title\n\nText\n")
        self.assertIn("must not have a bug.md", self.check(UNKNOWN))

    def test_a_known_cause_must_not_have_a_task_text(self):
        self.write("task.md", "# Title\n\nText\n")
        self.assertIn("must not have a task.md", self.check())

    def test_the_bug_text_must_say_that_an_unproven_cause_is_probable(self):
        self.write("bug.md", "# Title\n\nThis is the cause.\n")
        self.assertIn("probable", self.check(UNPROVEN))
        self.assertEqual(self.check(), "")

    def test_the_affected_version_must_match_the_evidence_and_the_fixed_version_must_differ(self):
        self.assertIn("affectedVersion", self.check(affectedVersion="v2"))
        self.assertIn("affectedVersion", self.check(affectedVersion=None))
        self.assertIn("fixedVersion", self.check(fixedVersion="v1"))
        self.assertEqual(self.check(fixedVersion="v2"), "")

    def test_accepts_another_test_with_the_same_cause_and_a_quote_from_its_own_errors(self):
        self.two_tests()
        self.assertEqual(self.check(alsoCases=[ALSO]), "")
        # Quotes stand as in the file, where a line break is written as \n and letters stay readable.
        self.assertEqual(self.check(alsoCases=[{**ALSO, "quote": "größer\\n\\nReceived"}]), "")
        self.assertEqual(self.check(alsoCases=[]), "")

    def test_rejects_as_other_test(self):
        self.two_tests()
        for name, also, expected in (
            ("the quote of another test", [{**ALSO, "quote": 'Received: "one"'}], "not in the errors of TC-002"),
            ("a quote that is too short", [{**ALSO, "quote": "500"}], "too short"),
            ("no quote", [{**ALSO, "quote": None}], "too short"),
            ("another file", [{**ALSO, "file": "app.log"}], "outcomes.json"),
            ("a test that is not in the run", [{**ALSO, "case": "TC-009"}], "TC-009 did not fail"),
            ("the same test twice", [ALSO, ALSO], "twice"),
            ("the test of the finding itself", [{**ALSO, "case": "TC-001", "quote": 'Received: "one"'}], "twice"),
            ("something that is not a list", {"also": ALSO}, "must be a list"),
        ):
            with self.subTest(name):
                self.assertIn(expected, self.check(alsoCases=also))

    def test_rejects_other_tests_that_this_cause_cannot_explain(self):
        self.two_tests(outcome="passed")
        self.assertIn("TC-002 did not fail", self.check(alsoCases=[ALSO]))
        for second in ({"outcome": "timeout"}, {"diagnostics": {"healthy": False}}, {"diagnostics": None}):
            with self.subTest(second):
                self.two_tests(**second)
                self.assertIn("cannot be a product defect", self.check(alsoCases=[ALSO]))
                self.assertEqual(self.check({"route": "environment"}, alsoCases=[ALSO]), "")
        self.two_tests()
        self.assertIn("unknown cause", self.check(UNKNOWN, alsoCases=[ALSO]))

    def test_rejects_a_finding_without_causes_or_ai_run_record(self):
        self.assertIn("no causes", self.check(causes=[]))
        for ai in (None, {}, {**AI, "costUsd": "0.1"}, {**AI, "durationSeconds": True}):
            with self.subTest(ai):
                self.assertIn("AI run record", self.check(ai=ai))

    def test_the_command_names_the_folder_and_fails(self):
        def run():
            return subprocess.run([sys.executable, SCRIPT, self.folder], capture_output=True, encoding="utf-8")

        self.write("finding.json", json.dumps(self.finding()))
        done = run()
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "Checked 1 findings.\n", ""))
        self.write("finding.json", json.dumps(self.finding({"route": "größer"})))
        done = run()
        self.assertEqual(done.returncode, 1)
        self.assertTrue(done.stderr.startswith(f"{self.folder}: cause 1: route must be"), done.stderr)
        # Python would read this as a number, but it is not valid JSON.
        self.write("finding.json", json.dumps(self.finding(ai={**AI, "costUsd": float("nan")})))
        self.assertNotEqual(run().returncode, 0)


if __name__ == "__main__":
    unittest.main()
