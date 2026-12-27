import contextlib
import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import approval_gate
import rerun_approval
from test_approval_gate import ANSWERS, APPROVALS, GATE, HUMAN, approval

OWN = "/environments/rerun"
RUN = "/actions/runs/200"
FILES = {"tests/b.spec.ts": "tag: ['@TC-002', '@regression']\n", "tests/a.spec.ts": "tag: '@TC-001'\n@TC-010\n", "tests/app.setup.ts": "@TC-099\n", "specs/x.md": "@TC-098\n"}


class RerunApproval(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        directory = contextlib.chdir(folder.name)
        directory.__enter__()
        self.addCleanup(directory.__exit__, None, None, None)
        self.git("init", "-q", "-b", "main")
        for name, value in (("user.name", "t"), ("user.email", "t@example.test"), ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
            self.git("config", name, value)
        self.commit(FILES)
        self.answers = {path.replace(GATE, OWN): answer for path, answer in copy.deepcopy(ANSWERS).items()}
        # The shape of GitHub's answer for run 51871014329.
        self.run_ = {"id": 200, "path": ".github/workflows/checks.yml", "event": "workflow_dispatch", "status": "completed", "conclusion": "failure",
                     "head_branch": "main", "head_sha": self.git("rev-parse", "HEAD"), "head_repository": {"full_name": f"{HUMAN}/tests"},
                     "actor": {"login": HUMAN}, "triggering_actor": {"login": HUMAN}, "display_title": "Checks v4.20.0"}
        self.answers[RUN] = self.run_

    def git(self, *arguments):
        return subprocess.run(["git", *arguments], check=True, capture_output=True, encoding="utf-8").stdout.strip()

    def commit(self, files):
        for name, text in files.items():
            Path(name).parent.mkdir(exist_ok=True)
            Path(name).write_text(text)
            self.git("add", "--", name)
        self.git("commit", "-qm", "x")

    def build(self):
        return rerun_approval.build(self.answers.__getitem__, f"{HUMAN}/tests", HUMAN, "200")

    def test_the_preview_names_version_commit_and_every_test(self):
        data = self.build()
        self.assertEqual(data, self.build())
        preview = json.loads(data)
        self.assertEqual(preview, {
            "kind": "rerun", "source": "200", "commit": self.run_["head_sha"], "title": "Checks v4.20.0",
            "text": f"Chatwoot v4.20.0\nCommit of the tests: {self.run_['head_sha']}\nTests:\n- TC-001: tests/a.spec.ts\n- TC-002: tests/b.spec.ts\n- TC-010: tests/a.spec.ts",
            "context": [], "references": {}, "links": {}, "investigate": []})

    def test_only_a_failed_run_that_the_owner_started_on_main(self):
        other = {"login": "someone"}
        for change in ({"conclusion": "success"}, {"conclusion": "cancelled"}, {"status": "in_progress", "conclusion": None}, {"event": "pull_request"},
                       {"event": "workflow_run"}, {"head_branch": "feature"}, {"path": ".github/workflows/rerun.yml"}, {"actor": other},
                       {"triggering_actor": other}, {"head_repository": {"full_name": "someone/tests"}}, {"head_repository": None}):
            with self.subTest(change):
                self.answers[RUN] = {**self.run_, **change}
                with self.assertRaisesRegex(approval_gate.Refused, "failed run"):
                    self.build()
        self.answers[RUN] = {**self.run_, "conclusion": "timed_out"}
        self.build()

    def test_a_run_without_a_clear_version_is_refused(self):
        for title in ("Checks", "Checks v4.20.0 x", "Checks v4.20.0\n", "Checks $(id)", "v4.20.0"):
            with self.subTest(title):
                self.answers[RUN] = {**self.run_, "display_title": title}
                with self.assertRaisesRegex(approval_gate.Refused, "version"):
                    self.build()

    def test_only_the_tests_of_the_failed_run(self):
        self.commit({"tests/c.spec.ts": "@TC-003\n"})
        with self.assertRaisesRegex(approval_gate.Refused, "commit"):
            self.build()

    def start(self, action="check"):
        env = {"GITHUB_REPOSITORY": f"{HUMAN}/tests", "GITHUB_REPOSITORY_OWNER": HUMAN, "GITHUB_RUN_ID": "9", "GH_TOKEN": "synthetic", "GITHUB_OUTPUT": "output"}
        with (mock.patch.dict("os.environ", env), mock.patch.object(approval_gate, "call", lambda path, token: self.answers[path]),
              contextlib.redirect_stdout(None), contextlib.redirect_stderr(None)):
            return rerun_approval.main(action, "200")

    def test_the_version_is_given_out_only_after_the_approval(self):
        self.assertEqual(self.start("preview"), 0)
        shown = Path("preview.json").read_bytes()
        self.assertFalse(Path("output").exists())
        for reviews in ([], [approval(preview=shown, environment="rerun", user=HUMAN)], [approval(environment="rerun")]):
            with self.subTest(reviews):
                self.answers[APPROVALS] = reviews
                self.assertEqual((self.start(), Path("output").exists()), (1, False))
        self.answers[APPROVALS] = [approval(preview=shown, environment="rerun")]
        self.assertEqual((self.start(), Path("output").read_text()), (0, "version=v4.20.0\n"))

    def test_a_loosened_gate_stops_it(self):
        self.start("preview")
        self.answers[APPROVALS] = [approval(preview=Path("preview.json").read_bytes(), environment="rerun")]
        self.answers[OWN]["can_admins_bypass"] = True
        self.assertEqual(self.start(), 1)


if __name__ == "__main__":
    unittest.main()
