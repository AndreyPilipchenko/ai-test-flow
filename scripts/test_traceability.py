import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from traceability import case_fingerprint, case_status, check_format, check_traceability

SCRIPT = Path(__file__).with_name("traceability.py")
SPEC = "# SPEC-001: Transcript privacy\n\n- **AC-1:** First rule\n- **AC-2:** Second rule\n"
HEADING = """| **1. CASE DETAILS** |  |  |  |  |
|---|---|---|---|---|
| **ID** | **Title** | **Coverage reference** | **Test type** | **Scenario type** |
"""
CASES = f"""# Test cases

{HEADING}| TC-001 | Address is private | AC-1, AC-2 | Functional | Negative |
| **3. STEPS** | **Step action** | **Step expected result** |  |  |
| **1** | Send it | It arrives |  |  |
"""
CURRENT = case_fingerprint(CASES, SPEC, "TC-001")


def tagged(case, fingerprint=CURRENT):
    return f"test('x', {{ tag: '@{case}', annotation: {{ type: 'case', description: '{case} {fingerprint}' }} }}, () => {{}});\n"


FINDING = {"id": "F-001", "spec": "SPEC-001", "case": "TC-001", "criteria": ["AC-1"], "status": "closed"}


def finding(**change):
    return json.dumps({**FINDING, **change})


def receipt(action, **change):
    return json.dumps({"finding": "F-001", "action": action, "result": "written", "workItem": 7, **change})


S = "ai-test-flow-tests/specs/SPEC-001-transcript-privacy/spec.md"
C = "ai-test-flow-tests/specs/SPEC-001-transcript-privacy/test-cases.md"
T = "ai-test-flow-tests/tests/a.spec.ts"
T2 = "ai-test-flow-tests/tests/deep/b.spec.ts"
P = "ai-test-flow-tests/package.json"
F = "findings/F-001/finding.json"
FILED = "findings/F-001/receipts/file.json"
CLOSED = "findings/F-001/receipts/close.json"
GOOD = {S: SPEC, C: CASES, P: "{}", T: tagged("TC-001"), F: finding(), FILED: receipt("file"), CLOSED: receipt("close")}
PASSED = {"version": "v1", "tests": [{"id": "TC-001", "outcome": "passed"}]}
EMPTY = {"version": "v1", "tests": []}
NO_TEST = {T: None}
NO_CASE = {path: None for path in (S, C, F, FILED, CLOSED)}
OTHER = {
    "ai-test-flow-tests/specs/SPEC-002-other/spec.md": "# SPEC-002: Other\n\n- **AC-1:** Rule\n",
    "ai-test-flow-tests/specs/SPEC-002-other/test-cases.md": "| TC-002 | Other | AC-1 | x |\n",
}


class Traceability(unittest.TestCase):
    def project(self, changes=None):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        for path, text in {**GOOD, **(changes or {})}.items():
            if text is not None:
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(text.encode())
        return root

    def check(self, changes=None, results=PASSED, base=None):
        return check_traceability(self.project(changes), results, base)

    def status(self, changes=None, results=None):
        return case_status(self.project(changes), results)["TC-001"].status

    def test_a_complete_chain_has_no_problems(self):
        self.assertEqual(self.check(), [])

    def test_windows_line_endings_are_accepted(self):
        self.assertEqual(self.check({S: SPEC.replace("\n", "\r\n"), C: CASES.replace("\n", "\r\n")}), [])

    def test_reports(self):
        needed = rf"a\.spec\.ts.*'TC-001 {CURRENT}'"
        for name, changes, expected in (
            ("spec heading does not match its folder", {S: SPEC.replace("SPEC-001", "SPEC-002")}, "heading"),
            ("spec has no criteria", {S: "# SPEC-001: Empty\n"}, "no acceptance criteria"),
            ("criterion defined twice", {S: f"{SPEC}- **AC-1:** Again\n"}, "AC-1 .*twice"),
            ("case defined twice", {C: f"{CASES}| TC-001 | Again | AC-1 | x |\n"}, "TC-001 is defined twice"),
            ("test-cases.md is missing", {C: None}, r"test-cases\.md is missing"),
            ("criterion has no case", {C: CASES.replace("AC-1, AC-2", "AC-1")}, "AC-2 has no test case"),
            ("case covers an unknown criterion", {C: CASES.replace("AC-2", "AC-9")}, "unknown AC-9"),
            ("case covers nothing", {C: CASES.replace("AC-1, AC-2", "")}, "TC-001 covers no criterion"),
            ("test repository was not downloaded", {P: None}, "ai-test-flow-tests is empty"),
            ("test repository has no specs", {S: None, C: None}, "ai-test-flow-tests has no specs"),
            ("test has no fingerprint", {T: "test('x', { tag: '@TC-001' }, () => {});"}, needed),
            ("test has an unreadable fingerprint", {T: tagged("TC-001", "later")}, needed),
            ("test has the fingerprint of another case", {T: tagged("TC-001").replace("'TC-001", "'TC-002")}, needed),
            ("only one of two tests has a fingerprint", {T: f"{tagged('TC-001')}test('y', {{ tag: '@TC-001' }}, () => {{}});"}, needed),
            ("test has an unknown case", {T2: "tag: '@TC-009'"}, "unknown case TC-009"),
            ("test has no case", {T2: "test('x', () => {});"}, r"b\.spec\.ts has no case tag"),
            ("test file names two cases", {C: f"{CASES}| TC-002 | Other | AC-1 | x |\n", T: "tag: '@TC-001'\ntag: '@TC-002'"}, r"a\.spec\.ts names more than one case"),
            ("finding id does not match its folder", {F: finding(id="F-002")}, "id must match"),
            ("finding names an unknown case", {F: finding(case="TC-009")}, "unknown case TC-009"),
            ("finding names the wrong spec", {F: finding(spec="SPEC-009")}, "SPEC-009"),
            ("finding names an uncovered criterion", {F: finding(criteria=["AC-9"])}, "AC-9"),
            ("finding names an unknown other case", {F: finding(alsoCases=[{"case": "TC-009"}])}, "unknown case TC-009"),
            ("finding names no criterion", {F: finding(criteria=[])}, "no criterion"),
            ("finding is not JSON", {F: "{"}, "not valid JSON"),
            ("finding is missing", {F: None}, "missing or not valid JSON"),
            ("finding has an unknown status", {F: finding(status="done")}, "status"),
            ("closed finding has no close receipt", {CLOSED: None}, "close receipt"),
            ("filed finding has no file receipt", {F: finding(status="filed"), FILED: None}, "file receipt"),
            ("receipts name different bugs", {CLOSED: receipt("close", workItem=8)}, "different work items"),
            ("an uncertain write counts as filed", {FILED: receipt("file", result="uncertain")}, "file receipt"),
        ):
            with self.subTest(name):
                self.assertRegex("\n".join(self.check(changes)), expected)

    def test_reports_an_automated_case_without_a_result(self):
        self.assertIn("TC-001 has no result in this run", self.check(results=EMPTY))

    def test_the_status_is_calculated_and_old_status_lines_are_ignored(self):
        self.assertEqual(self.status({C: f"{CASES}\n- **Automated:** none\n- **Planned:** TC-001\n"}), "automated")
        self.assertEqual(self.status(NO_TEST), "planned")
        self.assertEqual(self.status(results=PASSED), "automated")
        self.assertEqual(self.status(results=EMPTY), "error")
        self.assertEqual(self.status({T: "tag: '@TC-001'"}), "error")

    def test_a_changed_case_is_outdated_but_not_a_problem(self):
        for name, changes in (
            ("a step", {C: CASES.replace("Send it", "Send it twice")}),
            ("an expected result", {C: CASES.replace("It arrives", "It arrives once")}),
            ("a covered criterion", {S: SPEC.replace("Second rule", "Stricter rule")}),
        ):
            with self.subTest(name):
                self.assertEqual(self.status(changes, PASSED), "outdated")
                self.assertEqual(self.check(changes), [])
                self.assertEqual(case_status(self.project(changes))["TC-001"].outdated_tests, [T])

    def test_one_outdated_test_file_makes_the_case_outdated(self):
        self.assertEqual(self.status({T2: tagged("TC-001", "00000000")}), "outdated")

    def test_an_outdated_case_still_needs_a_result_and_must_not_lose_its_test(self):
        changed = {C: CASES.replace("Send it", "Send it twice")}
        self.assertIn("TC-001 has no result in this run", self.check(changed, EMPTY))
        self.assertEqual(self.check(NO_TEST, None, self.project(changed)), ["TC-001 has lost its only test"])

    def test_the_fingerprint_is_the_one_that_tests_already_record(self):
        self.assertEqual(CURRENT, "9b70e3d0")

    def test_the_fingerprint_stays_the_same_with(self):
        next_table = f"\n# Another case\n\n{HEADING}| TC-002 | Other | AC-3 | Functional | Positive |\n| **1** | Other step | Other result |  |  |\n"
        for name, cases, spec in (
            ("spaces and line endings", CASES.replace(" | ", "   |  ").replace("\n", "\r\n"), SPEC.replace("First rule", "First   rule ").replace("\n", "\r\n")),
            ("a new case in its own table", CASES + next_table, SPEC),
            ("a new case in the same table", f"{CASES}| TC-002 | Other | AC-3 | x |\n| **1** | Other step | x |\n", SPEC),
            ("another criterion", CASES, f"{SPEC}- **AC-3:** Third rule\n"),
        ):
            with self.subTest(name):
                self.assertEqual(case_fingerprint(cases, spec, "TC-001"), CURRENT)

    def test_several_tests_of_one_case_may_share_a_file(self):
        self.assertEqual(self.check({T: tagged("TC-001") * 2}), [])

    def test_a_planned_case_alone_is_not_a_problem(self):
        self.assertEqual(self.check(NO_TEST, EMPTY), [])

    def test_a_case_that_lost_its_test_is_a_problem_unless_the_case_is_gone_too(self):
        base = self.project()
        self.assertEqual(self.check(results=None, base=base), [])
        self.assertEqual(self.check(NO_TEST, None, base), ["TC-001 has lost its only test"])
        self.assertEqual(self.check({**NO_TEST, **NO_CASE, **OTHER}, None, base), [])
        # A finding still needs the case it names.
        self.assertIn(f"{F} names unknown case TC-001", self.check({**NO_TEST, S: None, C: None, **OTHER}, None, base))
        self.assertEqual(self.check(results=None, base=self.project(NO_TEST)), [])

    def test_a_base_without_its_test_repository_is_a_problem_not_an_empty_comparison(self):
        problems = self.check(results=None, base=self.project({P: None}))
        self.assertIn("base: ai-test-flow-tests is empty; clone the test repository into it", problems)

    def run_command(self, root, *arguments):
        return subprocess.run([sys.executable, SCRIPT, *arguments], cwd=root, capture_output=True, encoding="utf-8")

    def test_the_command_shows_the_status_and_fails_on_a_problem(self):
        done = self.run_command(self.project())
        self.assertEqual((done.returncode, done.stdout), (0, "TC-001 automated\nEvery link is complete.\n"), done.stderr)
        # An empty first argument means no outcomes, as the test repository calls it.
        done = self.run_command(self.project(NO_TEST), "", "--base", str(self.project()))
        self.assertEqual((done.returncode, done.stderr), (1, "TC-001 has lost its only test\n"))
        done = self.run_command(self.project({C: CASES.replace("Send it", "Send it twice")}))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(re.search(r"TC-001 outdated\n- .*a\.spec\.ts was written for an earlier text of TC-001\..*'TC-001 [0-9a-f]{8}'", done.stdout), done.stdout)


class Format(unittest.TestCase):
    """The format of one spec, also used for a draft before it has test cases."""

    GOOD = "# SPEC-007: Lamps\n\n- **AC-1:** They shine\n- **AC-2:** They stop\n"

    def test_a_good_spec_gives_its_criteria(self) -> None:
        self.assertEqual(check_format("specs/SPEC-007-lamps/spec.md", self.GOOD), ([], ["AC-1", "AC-2"]))

    def test_names_what_is_wrong(self) -> None:
        for path, text, expected in (
            ("specs/SPEC-008-lamps/spec.md", self.GOOD, "heading must start with"),
            ("ideas/lamps/spec.md", self.GOOD, "folder must be named like SPEC-001-short-name"),
            ("specs/SPEC-007-lamps/spec.md", "# SPEC-007: Lamps\n\nMaybe test lamps.\n", "no acceptance criteria"),
            ("specs/SPEC-007-lamps/spec.md", self.GOOD.replace("AC-2", "AC-1"), "AC-1 is defined twice"),
        ):
            with self.subTest(expected):
                self.assertIn(expected, " ".join(check_format(path, text)[0]))


if __name__ == "__main__":
    unittest.main()
