import json
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

import collect_records

NOW = datetime(2027, 1, 1, tzinfo=UTC)
LATER, SOON = "2027-03-01T00:00:00Z", "2027-01-10T00:00:00Z"
OWNER, REPOSITORY = "AndreyPilipchenko", collect_records.REPOSITORY


def address(run):
    return f"https://github.com/{REPOSITORY}/actions/runs/{run}"


def finding(name, route="product-defect"):
    return {
        "id": name, "status": "open", "case": "TC-001", "spec": "SPEC-001", "criteria": ["AC-1"],
        "causes": [{"route": route, "summary": "A cause", "confidence": "probable", "evidence": []}],
        "doubts": [], "notRead": {}, "ai": {"model": "m", "calls": 1, "durationSeconds": 1, "costUsd": 0.1, "result": "finished"},
    }


class GitHub:
    """The answers of GitHub about finished requests."""

    def __init__(self):
        self.artifacts, self.runs, self.receipts = [], {}, {}

    def add(self, run, name, action="file", commit="", expires=LATER, expired=False, title=None, **changes):
        self.artifacts.append({"expired": expired, "expires_at": expires, "workflow_run": {"id": run}})
        self.runs[run] = {"path": collect_records.WORKFLOW, "head_branch": "main", "head_repository": {"full_name": REPOSITORY},
                          "conclusion": "success", "display_title": title or f"Publish bug: {action} {name}", **changes}
        self.receipts[run] = {"finding": name, "action": action, "result": "written", "workItem": run, "approvedBy": OWNER,
                              "approvalRun": address(run), "commit": commit}

    def get(self, path):
        # Two pages, because GitHub sends long lists in parts.
        return [{"artifacts": self.artifacts[:1]}, {"artifacts": self.artifacts[1:]}] if "?" in path else self.runs[int(path.split("/")[-1])]

    def download(self, run):
        return json.dumps(self.receipts[run]).encode()


class CollectRecords(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "repository"
        self.root.mkdir()
        self.github = GitHub()
        self.git("init", "-q", "-b", "main")
        for name, value in (("user.name", "t"), ("user.email", "t@example.test"), ("commit.gpgsign", "false"), ("core.autocrlf", "false"), ("core.fileMode", "false")):
            self.git("config", name, value)
        self.write("README.md", "main")
        self.commit_main()

    def git(self, *arguments):
        return collect_records.git(self.root, *arguments).strip()

    def write(self, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8")

    def commit_main(self):
        self.git("add", ".")
        self.git("commit", "-qm", "main")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def on_main(self, name):
        self.write(f"findings/{name}/finding.json", json.dumps(finding(name), indent=2))
        self.commit_main()

    def draft(self, name, route="product-defect", files=None, mode=None):
        self.git("switch", "-q", "--detach", "main")
        for path, text in {f"findings/{name}/finding.json": json.dumps(finding(name, route), indent=2), **(files or {})}.items():
            self.write(path, text)
        self.git("add", ".")
        if mode:
            self.git("update-index", f"--chmod={mode}", f"findings/{name}/finding.json")
        self.git("commit", "-qm", "draft")
        self.git("update-ref", f"refs/remotes/origin/bot/finding-{name.lower()}", "HEAD")
        commit = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        return commit

    def collect(self):
        receipts = collect_records.read_receipts(self.github.get, self.github.download, self.root, NOW)
        return collect_records.collect(self.root, self.root, receipts)

    def saved(self, path):
        return json.loads((self.root / "findings" / path).read_text(encoding="utf-8"))

    def test_collects_several_findings_and_says_what_is_approved(self):
        self.github.add(11, "F-002", commit=self.draft("F-002", files={"findings/F-002/prevention.md": "note"}))
        self.github.add(12, "F-003", commit=self.draft("F-003"))
        self.github.add(13, "F-003", "close")
        self.draft("F-004", "environment")
        records = self.collect()
        self.assertEqual(records.findings, {"F-002", "F-003", "F-004"})
        self.assertEqual(records.warnings, [])
        self.assertEqual((self.root / "findings/F-002/prevention.md").read_text(), "note")
        self.assertEqual(self.saved("F-002/receipts/file.json")["workItem"], 11)
        self.assertEqual((self.saved("F-002/finding.json")["status"], self.saved("F-003/finding.json")["status"]), ("open", "closed"))
        self.assertIn("[Filed](receipts/file.json), [Closed](receipts/close.json)", (self.root / "findings/F-003/finding.md").read_text())
        text = collect_records.describe(records)
        self.assertIn(f"| F-002 | Finding accepted, bug 11 filed | Approved in Slack by {OWNER}, [run]({address(11)}) |", text)
        self.assertIn(f"| F-003 | Bug 13 closed | Approved in Slack by {OWNER}, [run]({address(13)}) |", text)
        self.assertIn("| F-004 | Finding accepted, without a bug or task: Environment, probable | **Not yet approved.** Merging approves it |", text)

    def test_a_task_accepts_a_finding_with_an_unknown_cause(self):
        files = {"findings/F-002/task.md": "# Title\n\ntext"}
        self.github.add(14, "F-002", "task", commit=self.draft("F-002", "unknown", files))
        self.draft("F-003", "unknown", {"findings/F-003/task.md": "# Title\n\ntext"})
        self.github.add(15, "F-004", "task", expired=True)
        text = collect_records.describe(self.collect())
        self.assertIn(f"| F-002 | Finding accepted, task 14 created | Approved in Slack by {OWNER}, [run]({address(14)}) |", text)
        self.assertIn("| F-003 | Finding accepted, without a bug or task: Unknown, probable | **Not yet approved.** Merging approves it |", text)
        self.assertRegex(text, r"F-004: the receipt of run 15 \(task\) has expired")
        self.assertEqual((self.saved("F-002/receipts/task.json")["workItem"], self.saved("F-002/finding.json")["status"]), (14, "open"))
        self.assertIn("[Task text](task.md), [Task created](receipts/task.json)", (self.root / "findings/F-002/finding.md").read_text())

    def test_a_change_after_a_task_was_approved_is_not_approved(self):
        commit = self.draft("F-002", "unknown")
        self.draft("F-002", "unknown", {"findings/F-002/task.md": "other text"})
        self.github.add(16, "F-002", "task", commit=commit)
        self.assertIn("| F-002 | Changes to the finding after its task was approved | **Not yet approved.**", collect_records.describe(self.collect()))

    def test_adds_a_new_receipt_to_a_finding_on_main(self):
        self.on_main("F-001")
        self.github.add(21, "F-001", "close")
        self.assertEqual(self.collect().findings, {"F-001"})
        self.assertEqual(self.saved("F-001/finding.json")["status"], "closed")
        self.commit_main()
        # The second time everything is on main.
        self.github.download = None
        self.assertEqual(self.collect(), collect_records.Records())

    def test_warns_about_a_receipt_that_expires_soon(self):
        self.github.add(31, "F-002", commit=self.draft("F-002"), expires=SOON)
        records = self.collect()
        self.assertEqual(records.findings, {"F-002"})
        self.assertRegex(records.warnings[0], r"F-002 \(file\) expires on 2027-01-10")

    def test_an_expired_receipt_marks_nothing(self):
        self.on_main("F-001")
        self.draft("F-002")
        self.github.add(41, "F-002", expired=True)
        self.github.add(42, "F-001", "close", expired=True)
        self.github.add(43, "F-009", expired=True, title="Publish bug")
        records = self.collect()
        self.assertEqual((records.findings, records.decisions), (set(), []))
        warnings = "\n".join(records.warnings)
        for expected in ("F-002: the receipt of run 41", "F-001: the receipt of run 42", "run 43 has expired, and the run does not name", "F-002 is left out"):
            self.assertIn(expected, warnings)
        self.assertEqual(self.saved("F-001/finding.json")["status"], "open")
        self.assertFalse((self.root / "findings/F-002/receipts").exists())

    def test_the_first_valid_receipt_counts(self):
        commit = self.draft("F-002")
        self.github.add(53, "F-002", commit=commit)
        self.github.add(52, "F-002", commit=commit)
        self.github.add(51, "F-002", expired=True)
        records = self.collect()
        self.assertEqual((self.saved("F-002/receipts/file.json")["workItem"], records.warnings), (52, []))

    def test_a_change_after_the_approval_is_not_approved(self):
        commit = self.draft("F-002")
        self.draft("F-002", files={"findings/F-002/bug.md": "other text"})
        self.github.add(61, "F-002", commit=commit)
        self.github.add(62, "F-003", commit="0" * 40)
        self.draft("F-003")
        text = collect_records.describe(self.collect())
        for name in ("F-002", "F-003"):
            self.assertIn(f"| {name} | Changes to the finding after its bug was approved | **Not yet approved.**", text)

    def test_leaves_out_unfinished_and_unsafe_drafts(self):
        self.draft("F-002")
        self.draft("F-003", "environment", {"scripts/x.py": "code"})
        self.draft("F-004", "environment", {"findings/F-004/receipts/file.json": "{}"})
        self.draft("F-005", "environment", mode="+x")
        records = self.collect()
        self.assertEqual(records.findings, set())
        for warning, reason in zip(records.warnings, ("not filed yet", "outside findings/F-003/", "own receipt", "ordinary files"), strict=True):
            self.assertIn(reason, warning)
        self.assertFalse((self.root / "scripts").exists())

    def test_ignores_runs_that_are_no_proof_and_stops_at_a_wrong_receipt(self):
        commit = self.draft("F-002")
        fork = {"full_name": "someone/ai-test-flow"}
        for run, changes in enumerate(({"path": "other.yml"}, {"head_branch": "bot/x"}, {"head_repository": fork}, {"conclusion": "failure"}), 71):
            self.github.add(run, "F-002", commit=commit, **changes)
        self.assertEqual(self.collect().findings, set())
        for change in ({"finding": "../x"}, {"result": "uncertain"}, {"approvalRun": address(1)}):
            with self.subTest(change):
                self.github.add(80, "F-002", commit=commit)
                self.github.receipts[80].update(change)
                with self.assertRaisesRegex(collect_records.Refused, "does not fit"):
                    self.collect()

    def test_pushes_only_after_yes_and_leaves_other_work_alone(self):
        self.github.add(91, "F-002", commit=self.draft("F-002"))
        origin = self.root.parent / "origin.git"
        self.git("init", "-q", "--bare", str(origin))
        self.git("remote", "add", "origin", str(origin))
        self.git("push", "-q", "origin", "main", "refs/remotes/origin/bot/finding-f-002:refs/heads/bot/finding-f-002")
        self.write("unfinished.txt", "work of the owner")
        branches = lambda: collect_records.git(origin, "for-each-ref", "--format=%(refname:short)", "refs/heads/records").split()
        for answer in ("", "n", EOFError, "y"):
            with (
                self.subTest(answer), mock.patch.multiple(collect_records, ROOT=self.root, get=self.github.get, download=self.github.download),
                mock.patch.object(collect_records, "check_findings") as check, mock.patch.object(collect_records, "gh", return_value="address") as gh,
                mock.patch("builtins.input", side_effect=[answer]), mock.patch("builtins.print"),
            ):
                self.assertEqual(collect_records.main(), 0)
                check.assert_called_once()
                self.assertEqual((len(branches()), gh.call_count), (1, 1) if answer == "y" else (0, 0))
        self.assertEqual(gh.call_args.args[:2], ("pr", "create"))
        changed = collect_records.git(origin, "diff", "--name-only", "main", branches()[0]).split()
        self.assertEqual(changed, [f"findings/F-002/{name}" for name in ("finding.json", "finding.md", "receipts/file.json")])
        self.assertEqual(self.git("status", "--porcelain"), "?? unfinished.txt")
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
