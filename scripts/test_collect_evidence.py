import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import collect_evidence
from collect_evidence import case_list, commits, write_evidence
from masking import Masking

SECRET = "Planted-Secret-12345"
MASKING = Masking({"APP_PASSWORD": SECRET})


class CollectEvidence(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_writes_redacted_files_including_subfolders(self):
        out = self.root / "ok"
        write_evidence(out, {"logs/app.log": f"user {SECRET}\r\naccess-token: abc123 größer", "run.json": "{}"}, MASKING)
        self.assertEqual((out / "logs" / "app.log").read_bytes().decode(), "user [REDACTED]\r\naccess-token: [REDACTED] größer")
        self.assertEqual((out / "run.json").read_text(), "{}")

    def test_writes_nothing_if_one_file_still_holds_a_secret_and_does_not_print_it(self):
        out = self.root / "leak"
        with self.assertRaisesRegex(ValueError, r"bad\.txt still contains a known secret") as caught:
            write_evidence(out, {"good.txt": "fine", "bad.txt": f"{SECRET[:9]}\n{SECRET[9:]}"}, MASKING)
        self.assertNotIn(SECRET[:9], str(caught.exception))
        self.assertFalse(out.exists())

    def test_refuses_to_mix_with_evidence_from_an_earlier_run(self):
        out = self.root / "twice"
        write_evidence(out, {"a.txt": "first"}, MASKING)
        with self.assertRaisesRegex(ValueError, "already exists"):
            write_evidence(out, {"b.txt": "second"}, MASKING)

    def test_names_the_commits_of_both_repositories_and_stops_if_the_tests_are_not_downloaded(self):
        tests = self.root / "ai-test-flow-tests"
        tests.mkdir()

        def create(cwd: Path) -> str:
            for arguments in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", cwd.name], ["rev-parse", "HEAD"]):
                command = ["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false", *arguments]
                done = subprocess.run(command, cwd=cwd, check=True, capture_output=True, text=True)
            return done.stdout.strip()

        commit = create(self.root)
        # Git would otherwise answer with the commit of the main repository.
        with self.assertRaisesRegex(ValueError, "clone ai-test-flow-tests"):
            commits(self.root)
        tests_commit = create(tests)
        self.assertEqual(commits(self.root), {"commit": commit, "testsCommit": tests_commit})

    def test_the_evidence_says_for_each_case_whether_its_test_was_up_to_date(self):
        def save(path: str, text: str) -> None:
            (self.root / "ai-test-flow-tests" / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / "ai-test-flow-tests" / path).write_text(text)

        def record(case: str, value: str) -> None:
            save(f"tests/{case}.spec.ts", f"test('x', {{ tag: '@{case}', annotation: {{ type: 'case', description: '{case} {value}' }} }}, () => {{}});")

        save("specs/SPEC-001-x/spec.md", "# SPEC-001: X\n\n- **AC-1:** Rule\n")
        save("specs/SPEC-001-x/test-cases.md", "| TC-001 | A | AC-1 | x |\n| TC-002 | B | AC-1 | x |\n| TC-003 | C | AC-1 | x |\n")
        outcomes = {"tests": [{"id": "TC-001"}, {"id": "TC-002"}]}
        fingerprint = case_list(self.root, outcomes)[0]["fingerprint"]
        record("TC-001", fingerprint)
        record("TC-002", "00000000")
        cases = case_list(self.root, outcomes)
        self.assertEqual([(case["id"], case["status"]) for case in cases], [("TC-001", "automated"), ("TC-002", "outdated"), ("TC-003", "planned")])
        self.assertEqual(cases[0], {"id": "TC-001", "status": "automated", "fingerprint": fingerprint})

    def collect(self, outcomes: str | None) -> tuple[Path, list[list[str]]]:
        """Runs the whole command with a stand-in for Docker."""
        calls = []
        if outcomes is not None:
            (self.root / "test-results").mkdir()
            (self.root / "test-results" / "outcomes.json").write_text(outcomes)
        (self.root / ".env").write_text(f"APP_PASSWORD={SECRET}\n")

        def docker(*arguments: str) -> bytes:
            calls.append(list(arguments))
            return b"chatwoot-web-1\timage:v1\tUp 2 minutes\n" if arguments[0] == "ps" else f"ready {SECRET}\r\nwarn größer\n".encode()

        before = os.getcwd()
        os.chdir(self.root)
        try:
            with mock.patch.object(collect_evidence, "docker", docker), mock.patch.object(collect_evidence, "commits", return_value={"commit": "a", "testsCommit": "b"}), \
                    mock.patch("builtins.print"), mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "77"}):
                self.assertEqual(collect_evidence.main("evidence", "chatwoot-"), 0)
        finally:
            os.chdir(before)
        return self.root / "evidence", calls

    def test_the_command_collects_outcomes_cases_logs_and_versions(self):
        evidence, calls = self.collect(json.dumps({"startedAt": "2026-12-28T10:00:30.500Z", "note": SECRET, "tests": []}))
        self.assertEqual(json.loads((evidence / "outcomes.json").read_text())["note"], "[REDACTED]")
        self.assertEqual(json.loads((evidence / "cases.json").read_text()), [])
        self.assertEqual((evidence / "logs" / "chatwoot-web-1.log").read_bytes().decode(), "ready [REDACTED]\r\nwarn größer\n")
        run = json.loads((evidence / "run.json").read_text())
        self.assertRegex(run.pop("collectedAt"), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
        self.assertEqual(run, {"commit": "a", "testsCommit": "b", "githubRun": "77",
                               "containers": [{"name": "chatwoot-web-1", "image": "image:v1", "status": "Up 2 minutes"}]})
        # The whole run plus a minute, so that no failure falls outside the logs.
        self.assertEqual(calls[1], ["logs", "--timestamps", "--since", "2026-12-28T09:59:30.500Z", "chatwoot-web-1"])

    def test_a_crashed_run_still_leaves_its_logs(self):
        evidence, calls = self.collect(None)
        self.assertEqual(sorted(path.name for path in evidence.iterdir()), ["logs", "run.json"])
        self.assertEqual(calls[1], ["logs", "--timestamps", "--tail", "500", "chatwoot-web-1"])


if __name__ == "__main__":
    unittest.main()
