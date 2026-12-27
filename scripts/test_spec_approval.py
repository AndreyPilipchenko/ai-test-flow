import contextlib
import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import approval_gate
import spec_approval
from test_approval_gate import ANSWERS, APPROVALS, GATE, HUMAN, approval

REPOSITORY = f"https://github.com/{HUMAN}/tests"
SPEC, CASES = "specs/SPEC-001-privacy/spec.md", "specs/SPEC-001-privacy/test-cases.md"
OTHER, NEW = "specs/SPEC-002-names/spec.md", "specs/SPEC-003-new/spec.md"
TEST = "tests/a.spec.ts"
START = {
    SPEC: "# SPEC-001: Privacy\n\n- **AC-1:** Old text\n",
    CASES: "| TC-001 | Private | AC-1 |\n| TC-002 | Public | AC-1 |\n",
    OTHER: "# SPEC-002: Names\n\n- **AC-1:** Name\n- **AC-2:** More\n",
    "specs/README.md": "# Specs\n",
    TEST: "tag: '@TC-001'\n",
}
CHANGE = {SPEC: "# SPEC-001: Privacy\n\n- **AC-1:** New text, see TC-001\n"}


def check_run(name, conclusion="success", status="completed", app=15368):
    return {"name": name, "status": status, "conclusion": conclusion, "app": {"id": app}}


GREEN = [check_run("checks"), check_run("chatwoot")]


class SpecApproval(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.origin, clone = Path(folder.name, "origin"), Path(folder.name, "clone")
        self.origin.mkdir()
        self.git("init", "-q", "-b", "main")
        for name, value in (("user.name", "t"), ("user.email", "t@example.test"), ("commit.gpgsign", "false"), ("core.autocrlf", "false"), ("core.fileMode", "false")):
            self.git("config", name, value)
        self.commit(START)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(clone)], check=True, capture_output=True)
        directory = contextlib.chdir(clone)
        directory.__enter__()
        self.addCleanup(directory.__exit__, None, None, None)
        self.answers = copy.deepcopy(ANSWERS)
        self.merged = []

    def git(self, *arguments):
        return subprocess.run(["git", "-C", str(self.origin), *arguments], check=True, capture_output=True, encoding="utf-8").stdout.strip()

    def commit(self, files, mode=None):
        """None deletes a file."""
        for name, text in files.items():
            path = self.origin / name
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(text if isinstance(text, bytes) else text.encode())
            self.git("add", "--", name)
            if mode:
                self.git("update-index", f"--chmod={mode}", "--", name)
        self.git("commit", "-qm", "x")

    def request(self, files=None, mode=None, checks=GREEN, **changes):
        """A pull request with these files, or with one more commit."""
        self.git("switch", "-q", *([] if "change" in self.git("branch") else ["-c"]), "change")
        self.commit(files or CHANGE, mode)
        self.head = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        self.answers["/pulls/7"] = {"state": "open", "draft": False, "title": "Clearer privacy", "base": {"ref": "main"}, "head": {"sha": self.head}, **changes}
        self.answers[f"/commits/{self.head}/check-runs?per_page=100"] = {"check_runs": checks}

    def build(self):
        return spec_approval.build(self.answers.__getitem__, REPOSITORY, "7")

    def refused(self, reason, *arguments, **changes):
        self.request(*arguments, **changes)
        with self.assertRaisesRegex(approval_gate.Refused, reason):
            self.build()

    def approve(self, **changes):
        self.answers[APPROVALS] = [approval(preview=self.build(), **changes)]

    def merge(self):
        def put(path, body):
            self.merged.append((path, body))
            return {"merged": True, "sha": "f" * 40}

        spec_approval.merge(self.answers.__getitem__, put, REPOSITORY, "7", "9", HUMAN)

    def not_merged(self, reason):
        with self.assertRaisesRegex(approval_gate.Refused, reason):
            self.merge()
        self.assertEqual(self.merged, [])

    # The preview

    def test_shows_every_line_and_the_tests_of_the_cases(self):
        self.request()
        preview = json.loads(self.build())
        self.assertEqual((preview["kind"], preview["source"], preview["commit"], preview["title"]), ("merge-spec", "7", self.head, "Clearer privacy"))
        self.assertTrue(preview["text"].startswith(f"diff --git a/{SPEC} b/{SPEC}\n"))
        self.assertIn("\n-- **AC-1:** Old text\n+- **AC-1:** New text, see TC-001\n", preview["text"])
        self.assertEqual(preview["investigate"], [])
        [section] = preview["context"]
        self.assertEqual(section["items"], [
            {"text": "TC-001", "quote": "", "name": TEST, "link": f"{REPOSITORY}/blob/main/{TEST}"},
            {"text": "TC-002: no test", "quote": "", "name": "", "link": ""},
        ])
        self.assertEqual(preview["links"], {"Pull request": f"{REPOSITORY}/pull/7", SPEC: f"{REPOSITORY}/blob/{self.head}/{SPEC}"})

    def test_links_numbers_to_their_line(self):
        self.request()
        folder = f"{REPOSITORY}/blob/{self.head}/specs/SPEC-001-privacy"
        self.assertEqual(json.loads(self.build())["references"], {
            "SPEC-001": f"{folder}/spec.md", "AC-1": f"{folder}/spec.md?plain=1#L3", "TC-001": f"{folder}/test-cases.md?plain=1#L1", "TC-002": f"{folder}/test-cases.md?plain=1#L2"})

    def test_does_not_link_a_criterion_that_two_changed_specs_have(self):
        self.request({**CHANGE, OTHER: START[OTHER] + "More\n"})
        references = json.loads(self.build())["references"]
        self.assertNotIn("AC-1", references)
        self.assertIn("SPEC-002-names/spec.md?plain=1#L4", references["AC-2"])

    def test_accepts_a_new_spec_and_shows_carriage_returns(self):
        self.request({NEW: "# SPEC-003: New\r\n"})
        self.assertIn("+# SPEC-003: New\r\n", json.loads(self.build())["text"])

    def test_names_a_test_that_is_on_main_only(self):
        self.request()
        self.commit({"tests/b.spec.ts": "tag: '@TC-002'\n"})
        self.assertEqual(json.loads(self.build())["context"][0]["items"][1]["name"], "tests/b.spec.ts")

    def test_builds_the_same_bytes_again(self):
        self.request()
        first = self.build()
        self.commit({"src/page.ts": "other work on main\n"})
        self.assertEqual(self.build(), first)

    # What cannot be approved in Slack

    def test_refuses_any_other_file(self):
        for path in (TEST, "specs/README.md", "specs/SPEC-001-privacy/expected.ts", "specs/SPEC-001-privacy/notes.md", "specs/SPEC-001-privacy/more/spec.md", ".github/workflows/checks.yml"):
            with self.subTest(path):
                self.setUp()
                self.refused("only specs and test cases", {**CHANGE, path: "x\n"})

    def test_refuses_a_deleted_or_renamed_file(self):
        self.refused("only specs and test cases", {CASES: None})
        self.setUp()
        self.refused("only specs and test cases", {SPEC: None, NEW: START[SPEC]})

    def test_refuses_what_is_not_an_ordinary_document(self):
        self.refused("only specs and test cases", CHANGE, "+x")
        self.setUp()
        self.refused("not readable text", {SPEC: b"\xff\xfe"})

    def test_refuses_a_failed_unfinished_or_missing_check(self):
        for checks in ([], GREEN[:1], [GREEN[0], check_run("chatwoot", "failure")], [GREEN[0], check_run("chatwoot", None, "in_progress")],
                       [GREEN[0], check_run("chatwoot", "skipped")], [*GREEN, check_run("extra", "failure")], [GREEN[0], check_run("chatwoot", app=1)]):
            with self.subTest(checks):
                self.setUp()
                self.refused("check", checks=checks)

    def test_refuses_a_pull_request_that_is_not_ready(self):
        for changes in ({"state": "closed"}, {"draft": True}, {"base": {"ref": "other"}}):
            with self.subTest(changes):
                self.setUp()
                self.refused("open pull request", **changes)

    def test_refuses_when_the_same_spec_changed_on_main(self):
        self.request()
        self.commit({CASES: "| TC-001 | Weaker | AC-1 |\n"})
        with self.assertRaisesRegex(approval_gate.Refused, "changed on main"):
            self.build()

    # The merge

    def test_merges_the_approved_commit_and_names_the_approval(self):
        self.request()
        self.approve()
        self.merge()
        [(path, body)] = self.merged
        self.assertEqual((path, body["sha"], body["merge_method"], body["commit_title"]), ("/pulls/7/merge", self.head, "squash", "Clearer privacy (#7)"))
        self.assertIn(self.answers[APPROVALS][0]["comment"], body["commit_message"])
        self.assertIn(f"{REPOSITORY}/actions/runs/9", body["commit_message"])

    def test_does_not_merge_after_a_change(self):
        def new_commit():
            self.request({SPEC: "# SPEC-001: Other\n"})

        def new_title():
            self.answers["/pulls/7"]["title"] = "Other"

        def main_changed():
            self.commit({CASES: "| TC-001 | Weaker | AC-1 |\n"})

        def check_failed():
            self.answers[f"/commits/{self.head}/check-runs?per_page=100"] = {"check_runs": [GREEN[0], check_run("chatwoot", "failure")]}

        for change, reason in ((new_commit, "fingerprint"), (new_title, "fingerprint"), (main_changed, "changed on main"), (check_failed, "check")):
            with self.subTest(change.__name__):
                self.setUp()
                self.request()
                self.approve()
                change()
                self.not_merged(reason)

    def test_does_not_merge_without_the_right_approval(self):
        self.request()
        self.approve(user=HUMAN)
        self.not_merged("exactly one approval")
        self.approve(state="rejected")
        self.not_merged("exactly one approval")
        self.answers[APPROVALS] = [approval(preview=b"other")]
        self.not_merged("fingerprint")
        self.approve()
        self.answers[GATE]["can_admins_bypass"] = True
        self.not_merged("gate")

    def test_does_not_claim_a_merge_that_github_did_not_confirm(self):
        self.request()
        self.approve()
        with self.assertRaises(approval_gate.Unknown):
            spec_approval.merge(self.answers.__getitem__, lambda path, body: {"merged": False}, REPOSITORY, "7", "9", HUMAN)


if __name__ == "__main__":
    unittest.main()
