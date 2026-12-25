import tempfile
import unittest
from pathlib import Path

from root_cause.evidence import Evidence, Refused
from root_cause.tests.samples import CASE, write_run, write_spec


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "evidence"

    def load(self, case=CASE, second=None, **run):
        write_run(self.folder, **run)
        write_spec(self.folder)
        if second is not None:
            write_run(self.folder / "second", **second)
        return Evidence(self.folder, case)

    def test_refuses_a_case_that_passed_or_is_absent(self):
        with self.assertRaisesRegex(Refused, "passed"):
            self.load(outcome="passed")
        with self.assertRaisesRegex(Refused, "TC-009"):
            Evidence(self.folder, "TC-009")

    def test_refuses_a_folder_that_is_not_evidence(self):
        self.folder.mkdir()
        with self.assertRaisesRegex(Refused, "run.json"):
            Evidence(self.folder, CASE)

    def test_a_crashed_run_is_analysed_from_its_logs(self):
        evidence = self.load(outcomes=False)
        self.assertIsNone(evidence.first.result(CASE))
        self.assertIn("ConnectionBad", evidence.select())

    def test_an_absent_case_is_allowed_when_the_run_reported_errors(self):
        write_run(self.folder, case="TC-009", errors=["worker crashed"])
        self.assertIsNone(Evidence(self.folder, CASE).first.result(CASE))

    def test_selects_the_result_the_spec_and_the_logs_of_the_run(self):
        text = self.load(second={"outcome": "passed", "version": "v2"}).select()
        for expected in ("agent.private@example.test", "AC-1", "4| 2026-01-01T10:00:13", "Email sent", 'second/outcomes.json', '"v2"'):
            self.assertIn(expected, text)
        for left_out in ("long before", "long after", "GET /health"):
            self.assertNotIn(left_out, text)

    def test_leaves_out_other_cases(self):
        self.load()
        text = (self.folder / "outcomes.json").read_text()
        other = text[text.rindex("    {\n") :].split("\n  ]")[0].replace(CASE, "TC-002").replace("agent.private", "other.case")
        (self.folder / "outcomes.json").write_text(text.replace("\n  ]\n}", ",\n" + other + "\n  ]\n}"))
        text = Evidence(self.folder, CASE).select()
        self.assertIn("agent.private", text)
        self.assertNotIn("other.case", text)

    def test_warnings_come_first_when_space_is_short_and_the_rest_is_counted(self):
        noise = "".join(f"2026-01-01T10:00:14.{i:09}Z ordinary line {i}\n" for i in range(3000))
        evidence = self.load(log="2026-01-01T10:00:11.000000000Z WARN the important one\n" + noise)
        text = evidence.select()
        self.assertLessEqual(len(text), 60_000)
        self.assertIn("the important one", text)
        self.assertIn("ordinary line 2999", text)
        shown = text.count("ordinary line")
        self.assertEqual(evidence.not_read()["logs/app.log"], 3000 - shown)

    def test_a_very_long_line_does_not_push_out_everything(self):
        evidence = self.load(log="2026-01-01T10:00:11.000000000Z ERROR " + "x" * 100_000 + "\n2026-01-01T10:00:12.000000000Z small\n")
        self.assertIn("small", evidence.select())
        self.assertEqual(evidence.not_read()["logs/app.log"], 1)

    def test_search_finds_lines_that_were_left_out(self):
        evidence = self.load()
        evidence.select()
        before = evidence.not_read()["logs/app.log"]
        self.assertIn("1| 2026-01-01T09:00:00", evidence.search(["LONG BEFORE"]))
        self.assertEqual(evidence.not_read()["logs/app.log"], before - 1)
        self.assertIn("nothing found", evidence.search(["no such text"]))
        self.assertIn("nothing found", evidence.search([" "]))

    def test_finds_quotes_with_their_line(self):
        evidence = self.load()
        self.assertEqual(evidence.find("logs/app.log", "PG::ConnectionBad")[1], 4)
        # As printed by the test, and as stored in JSON.
        stored, _ = evidence.find("outcomes.json", 'Received: "agent.private@example.test"')
        self.assertEqual(stored, 'Received: \\"agent.private@example.test\\"')

    def test_rejects_wrong_quotes(self):
        evidence = self.load()
        for file, quote in (("logs/app.log", "never happened"), ("logs/app.log", "ERROR"), ("logs/app.log", " " * 20),
                            ("other.log", "PG::ConnectionBad"), ("../spec.md", "PG::ConnectionBad"), ("run.json", "PG::ConnectionBad")):
            with self.subTest((file, quote)):
                self.assertIsInstance(evidence.find(file, quote), str)

    def test_quotes_the_result_of_the_right_case(self):
        evidence = self.load(second={"outcome": "passed"})
        quote = evidence.result_quote(evidence.second)
        self.assertEqual(quote["file"], "second/outcomes.json")
        self.assertIn(CASE, quote["quote"])
        self.assertIn('"outcome": "passed"', quote["quote"])
        line = (self.folder / quote["file"]).read_text().splitlines()[quote["line"] - 1]
        self.assertIn(CASE, line)


if __name__ == "__main__":
    unittest.main()
