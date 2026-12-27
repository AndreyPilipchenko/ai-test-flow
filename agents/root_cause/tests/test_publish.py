import base64
import hashlib
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from root_cause import publish
from root_cause.publish import Drafts, NotAllowed, Unavailable

MAIN = "a" * 40


def name_of(value) -> str:
    return hashlib.sha1(json.dumps(value, sort_keys=True).encode()).hexdigest()


class FakeRepository:
    """GitHub's store of files, with the calls that publishing needs."""

    def __init__(self):
        self.blobs, self.trees, self.refs = {}, {"main-tree": {"README.md": "r"}}, {"main": MAIN}
        self.commits = {MAIN: {"tree": "main-tree", "parents": []}}
        self.events, self.calls, self.fail = [], [], {}

    def send(self, method, path, token, body=None):
        self.calls.append((method, path))
        for part, status in self.fail.items():
            if part in path and method == "POST":
                if status is None:
                    raise Unavailable("GitHub did not answer")
                return status, b""
        status, answer = self.route(method, path.removeprefix("/repos/owner/ai-test-flow/"), body)
        return status, json.dumps(answer).encode()

    def route(self, method, path, body):
        if method == "PATCH":
            branch = path.removeprefix("git/refs/heads/")
            assert body["force"] is False and self.commits[body["sha"]]["parents"] == [self.refs[branch]]
            self.refs[branch] = body["sha"]
            return 200, {}
        if method == "GET":
            if match := re.fullmatch(r"git/trees/([\w-]+)\?recursive=1", path):
                return 200, {"truncated": False, "tree": [{"path": name, "type": "blob", "sha": sha} for name, sha in self.trees[match[1]].items()]}
            if match := re.fullmatch(r"git/ref/heads/(.+)", path):
                return (200, {"object": {"sha": self.refs[match[1]]}}) if match[1] in self.refs else (404, {})
            if match := re.fullmatch(r"git/commits/(\w+)", path):
                return 200, {"tree": {"sha": self.commits[match[1]]["tree"]}}
            if match := re.fullmatch(r"contents/(.+)\?ref=main", path):
                files = self.trees[self.commits[self.refs["main"]]["tree"]]
                return (200 if any(name.startswith(match[1] + "/") for name in files) else 404), {}
        if path == "git/blobs":
            data = base64.b64decode(body["content"])
            sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
            self.blobs[sha] = data
            return 201, {"sha": sha}
        if path == "git/trees":
            assert all((entry["mode"], entry["type"]) == ("100644", "blob") for entry in body["tree"])
            files = {**self.trees[body["base_tree"]], **{entry["path"]: entry["sha"] for entry in body["tree"]}}
            files = {name: sha for name, sha in files.items() if sha}
            sha = next((name for name, tree in self.trees.items() if tree == files), name_of(files))
            self.trees[sha] = files
            return 201, {"sha": sha}
        if path == "git/commits":
            sha = name_of([body, len(self.commits)])
            self.commits[sha] = body
            return 201, {"sha": sha}
        if path == "git/refs":
            self.refs[body["ref"].removeprefix("refs/heads/")] = body["sha"]
            return 201, {}
        if path == "dispatches":
            self.events.append(body)
            return 204, {}
        raise AssertionError(f"Unexpected call: {method} {path}")


class PublishTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.draft = Path(temporary.name) / "draft"
        (self.draft / "evidence" / "logs").mkdir(parents=True)
        (self.draft / "finding.json").write_bytes(b'{"id": "F-003"}\r\n')
        (self.draft / "evidence" / "logs" / "app.log").write_bytes(b"\xff not text")
        self.server = FakeRepository()
        self.drafts = Drafts("7", "")
        self.drafts.owner, self.drafts.token, self.drafts.token_until = "owner", "t", float("inf")
        self.drafts.send = self.server.send

    def branch(self):
        commit = self.server.commits[self.server.refs["bot/finding-f-003"]]
        return commit, {name: self.server.blobs.get(sha) for name, sha in self.server.trees[commit["tree"]].items()}

    def test_the_branch_holds_main_and_exactly_the_draft(self):
        self.drafts.publish(self.draft, "F-003", "file")
        commit, files = self.branch()
        self.assertEqual((commit["parents"], commit["message"]), ([MAIN], "Draft of finding F-003"))
        self.assertEqual(files, {"README.md": None, "findings/F-003/finding.json": b'{"id": "F-003"}\r\n', "findings/F-003/evidence/logs/app.log": b"\xff not text"})
        self.assertEqual(self.server.events, [{"event_type": "publish-bug", "client_payload": {"finding": "F-003", "action": "file"}}])
        self.assertEqual(self.server.refs["main"], MAIN)

    def test_without_an_action_nothing_is_requested(self):
        self.drafts.publish(self.draft, "F-003", None)
        self.assertEqual((len(self.branch()[1]), self.server.events), (3, []))

    def test_a_second_try_uses_the_branch_of_the_first(self):
        self.server.fail = {"dispatches": None}
        with self.assertRaises(Unavailable):
            self.drafts.publish(self.draft, "F-003", "task")
        first = self.server.refs["bot/finding-f-003"]
        self.server.fail = {}
        self.drafts.publish(self.draft, "F-003", "task")
        self.assertEqual((self.server.refs["bot/finding-f-003"], len(self.server.events)), (first, 1))

    def test_never_replaces_another_draft_or_a_finding_on_main(self):
        self.drafts.publish(self.draft, "F-003", None)
        before = dict(self.server.refs)
        (self.draft / "finding.json").write_text("other")
        with self.assertRaisesRegex(NotAllowed, "exists already"):
            self.drafts.publish(self.draft, "F-003", "file")
        self.server.trees["main-tree"]["findings/F-004/finding.json"] = "x"
        with self.assertRaisesRegex(NotAllowed, "on main"):
            self.drafts.publish(self.draft, "F-004", "file")
        self.assertEqual((self.server.refs, self.server.events), (before, []))

    def test_a_new_version_follows_its_earlier_one_on_the_same_branch(self):
        (self.draft / "task.md").write_text("old")
        self.drafts.publish(self.draft, "F-003", "task")
        first = self.server.refs["bot/finding-f-003"]
        new = self.draft.with_name("new")
        shutil.copytree(self.draft, new)
        (new / "task.md").rename(new / "bug.md")
        self.drafts.publish(new, "F-003", "file", [self.draft])
        commit, files = self.branch()
        self.assertEqual(commit["parents"], [first])
        self.assertIn("findings/F-003/bug.md", files)
        self.assertNotIn("findings/F-003/task.md", files)
        # A repeated try finds its own version.
        self.drafts.publish(new, "F-003", "file", [self.draft])
        self.assertEqual((self.branch()[0], len(self.server.events)), (commit, 3))

    def test_a_new_version_never_replaces_a_draft_of_someone_else(self):
        self.drafts.publish(self.draft, "F-003", None)
        before = dict(self.server.refs)
        own, new = self.draft.with_name("own"), self.draft.with_name("new")
        for folder in (own, new):
            shutil.copytree(self.draft, folder)
            (folder / "bug.md").write_text(folder.name)
        with self.assertRaisesRegex(NotAllowed, "exists already"):
            self.drafts.publish(new, "F-003", "file", [own])
        self.assertEqual((self.server.refs, self.server.events), (before, []))

    def test_a_refused_step_starts_no_request(self):
        for step in ("git/blobs", "git/trees", "git/commits", "git/refs"):
            self.server.fail = {step: 403}
            with self.subTest(step), self.assertRaises(NotAllowed):
                self.drafts.publish(self.draft, "F-003", "file")
        self.assertEqual((self.server.events, list(self.server.refs)), ([], ["main"]))

    def test_refuses_names_that_the_workflow_refuses(self):
        (self.draft / "evidence" / "a b.log").write_text("x")
        with self.assertRaisesRegex(NotAllowed, "simple names"):
            self.drafts.publish(self.draft, "F-003", "file")
        self.assertEqual(self.server.calls, [])

    def test_its_token_may_only_write_content_of_this_repository(self):
        self.assertEqual(publish.Drafts.rights, {"repositories": ["ai-test-flow"], "permissions": {"contents": "write"}})


if __name__ == "__main__":
    unittest.main()
