import base64
import json
import re
import tempfile
import unittest
from pathlib import Path

from build_report import build_report, find_secret, generate, remove_analytics
from masking import Masking

SECRET = "Planted/Secret+12345"
MASKING = Masking({"APP_PASSWORD": SECRET})
TITLE = "Address is private"
WRAPPED = f"{SECRET[:9]}\n{SECRET[9:]}"


def encoded(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


def step(name, **more):
    return {"name": name, "status": "passed", "stage": "finished", "steps": [], "attachments": [], "parameters": [], "start": 1, "stop": 2, **more}


RESULT = {
    **step(TITLE),
    "uuid": "7eef9012-97c7-4804-8e0d-9f84dc74fa11",
    "historyId": "a",
    "testCaseId": "a",
    "fullName": "a.spec.ts",
    "status": "failed",
    "statusDetails": {"message": f'Expected: "support"\nReceived: "agent.a.private" {SECRET}', "trace": f"at login({SECRET})"},
    "labels": [{"name": "tag", "value": "TC-001"}],
    "parameters": [{"name": "access-token", "value": "session-value-1"}, {"name": "note", "value": SECRET}],
    "steps": [step(f"Sign in with {SECRET}", steps=[step('Fill "typed-value-1"')])],
    "attachments": [
        {"name": "transcript", "type": "text/plain", "source": "1-attachment.txt"},
        {"name": "headers", "type": "application/json", "source": "2-attachment.json"},
    ],
}
FILES = {
    "1-result.json": json.dumps(RESULT),
    "1-attachment.txt": f"mail for {SECRET}\nencoded {encoded(f'user:{SECRET}')}\nFrom: agent.a.private@staff.example.test",
    "2-attachment.json": json.dumps({"headers": [{"name": "Cookie", "value": "session-value-2"}], "password": "session-value-3"}),
}
RECORDED = {"id": "TC-001", "title": TITLE, "outcome": "failed"}
OUTCOMES = {"version": "v1", "startedAt": "", "errors": [], "tests": [RECORDED]}


class BuildReport(unittest.TestCase):
    def setup_run(self, files=FILES, tests=(RECORDED,)):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        (folder / "raw").mkdir()
        for name, text in files.items():
            (folder / "raw" / name).write_bytes(text if isinstance(text, bytes) else text.encode())
        (folder / "outcomes.json").write_text(json.dumps({**OUTCOMES, "tests": list(tests)}))
        return folder / "raw", folder / "outcomes.json", folder / "report"

    def test_builds_one_readable_file_without_secrets_or_analytics_and_deletes_the_raw_data(self):
        raw, outcomes, report = self.setup_run()
        build_report(raw, outcomes, report, MASKING)
        html = (report / "index.html").read_text(encoding="utf-8")
        text = "\n".join(base64.b64decode(block).decode(errors="replace") for block in re.findall(r'd\("[^"]+","([^"]+)"\)', html))
        self.assertFalse(find_secret(html, MASKING))
        for hidden in (SECRET, "session-value", "typed-value"):
            self.assertNotIn(hidden, text)
        for kept in ("TC-001", TITLE, "support", "agent.a.private", "agent.a.private@staff.example.test", "Sign in with [REDACTED]"):
            self.assertIn(kept, text)
        self.assertNotIn("googletagmanager", html)
        self.assertFalse(raw.exists())

    def test_the_same_search_finds_the_secret_in_a_report_built_from_unmasked_data(self):
        raw, _, report = self.setup_run()
        html = generate(raw, report, "unmasked")
        self.assertNotIn(SECRET, html, "a plain search misses it")
        self.assertTrue(find_secret(html, MASKING))

    def test_refuses_leaves_nothing_and_does_not_print_the_secret(self):
        for name, files, tests, reason in (
            ("no raw results", {}, [RECORDED], "No raw results"),
            ("a file that is not text", {**FILES, "3-attachment.zip": bytes([80, 75, 3, 4, 0, 255])}, [RECORDED], r"3-attachment\.zip is not text"),
            ("a file with a zero byte", {**FILES, "3-attachment.txt": b"a\0b"}, [RECORDED], r"3-attachment\.txt is not text"),
            ("a file with broken text", {**FILES, "3-attachment.txt": bytes([65, 255, 254])}, [RECORDED], r"3-attachment\.txt is not text"),
            ("a result that is not valid JSON", {**FILES, "1-result.json": "{"}, [RECORDED], r"1-result\.json is not valid"),
            ("a secret that masking cannot remove", {**FILES, "1-attachment.txt": WRAPPED}, [RECORDED], r"1-attachment\.txt still contains"),
            ("another result than recorded", FILES, [{**RECORDED, "outcome": "passed"}], "differ"),
            ("another case than recorded", FILES, [{**RECORDED, "id": "TC-002"}], "differ"),
            ("a recorded test that is missing", FILES, [RECORDED, {"id": "TC-002", "title": "Other", "outcome": "passed"}], "differ"),
            ("a test that ran twice", {**FILES, "2-result.json": json.dumps({**RESULT, "status": "passed"})}, [RECORDED], "differ"),
        ):
            with self.subTest(name):
                raw, outcomes, report = self.setup_run(files, tests)
                with self.assertRaisesRegex(ValueError, reason) as caught:
                    build_report(raw, outcomes, report, MASKING)
                self.assertNotIn(SECRET[:9], str(caught.exception))
                self.assertEqual((report.exists(), raw.exists()), (False, False))

    def test_searches_inside_encoded_blocks_also_for_a_line_wrapped_secret(self):
        self.assertTrue(find_secret(f'd("a","{encoded(f"text {WRAPPED} text")}")', MASKING))
        self.assertTrue(find_secret(encoded(f"text {WRAPPED} text").rstrip("=") + "A", MASKING))
        self.assertFalse(find_secret(f'd("a","{encoded("text without it, long enough")}")', MASKING))

    def test_deletes_the_raw_data_even_if_the_outcomes_are_missing(self):
        raw, outcomes, report = self.setup_run()
        with self.assertRaises(OSError):
            build_report(raw, outcomes.with_name("none.json"), report, MASKING)
        self.assertFalse(raw.exists())

    def test_refuses_a_report_without_exactly_one_analytics_block(self):
        block = """<script async src="https://www.googletagmanager.com/gtag/js?id=G-1"></script>\n<script>\n gtag('config', 'G-1');\n</script>"""
        self.assertEqual(remove_analytics(f"<a>{block}<b>"), "<a><b>")
        for html in ("<a><b>", block + block):
            with self.assertRaisesRegex(ValueError, "analytics"):
                remove_analytics(html)

    def test_a_skipped_or_failed_result_agrees_with_blocked_a_passed_one_does_not(self):
        def build(status):
            raw, outcomes, report = self.setup_run({**FILES, "1-result.json": json.dumps({**RESULT, "status": status})}, [{**RECORDED, "outcome": "blocked"}])
            build_report(raw, outcomes, report, MASKING)

        with self.assertRaisesRegex(ValueError, "differ"):
            build("passed")
        build("skipped")


if __name__ == "__main__":
    unittest.main()
