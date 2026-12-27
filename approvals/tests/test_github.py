import hashlib
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import github
from tests.samples import CLOSE, KEY, OWNER, PREVIEW, RERUN, FakeServer, connect


class WaitingSteps(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer()
        self.github = connect(self.server)

    def refused(self, reason, repository="ai-test-flow", **changes):
        self.server.add(1, repository=repository, **changes)
        with self.assertRaisesRegex(github.Refused, reason):
            self.github.load(repository, 1)

    def item(self, **changes) -> dict:
        return {"context": [{"title": "x", "folded": False, "items": [{"text": "", "quote": "", "name": "", "link": "", **changes}]}]}

    def test_loads_a_request_of_the_owner(self):
        self.server.add(1)
        self.assertEqual(self.github.waiting(), [("ai-test-flow", 1)])
        request = self.github.load("ai-test-flow", 1)
        self.assertEqual(request.preview, PREVIEW)
        self.assertEqual(request.fingerprint, hashlib.sha256(json.dumps(PREVIEW).encode()).hexdigest())
        self.assertEqual((request.starter, request.owner, request.environment), (OWNER, OWNER, "azure-devops"))

    def test_the_token_is_limited(self):
        self.github.waiting()
        self.github.waiting()
        self.assertEqual(self.server.token_requests, [
            {"repositories": ["ai-test-flow", "ai-test-flow-tests"], "permissions": {"actions": "read", "deployments": "write"}}])

    def test_the_agent_bot_may_ask_for_a_bug_or_task_only(self):
        bot = {"login": github.AGENT_BOT}
        started = {"actor": bot, "triggering_actor": bot, "event": "repository_dispatch"}
        for kind in ("file-bug", "create-task"):
            self.server.add(1, preview={"kind": kind}, **started)
            self.assertEqual(self.github.load("ai-test-flow", 1).starter, github.AGENT_BOT)
        self.refused("started by", preview={"kind": "close-bug"}, **started)
        self.refused("started by", **{**started, "event": "workflow_dispatch"})

    def test_a_spec_waits_in_the_test_repository(self):
        spec = {"environment": "spec-approval", "path": ".github/workflows/approve-spec.yml", "preview": {"kind": "merge-spec", "source": "15"}}
        self.server.add(1, repository="ai-test-flow-tests", **spec)
        self.assertEqual(self.github.load("ai-test-flow-tests", 1).preview["kind"], "merge-spec")
        self.refused("kind", repository="ai-test-flow-tests", **{**spec, "preview": {"kind": "file-bug"}})

    def test_a_rerun_is_started_by_github_after_a_run_of_the_owner(self):
        self.server.add(300, **RERUN)
        self.assertEqual(self.github.load("ai-test-flow-tests", 300).preview["source"], "200")
        bot = {"login": github.AGENT_BOT}
        for reason, change in (
            ("started by", {"event": "workflow_dispatch"}),
            ("started by", {"event": "repository_dispatch"}),
            ("started by", {"actor": bot, "triggering_actor": bot}),
            ("main", {"head_branch": "feature"}),
            ("kind", {"preview": {**RERUN["preview"], "kind": "merge-spec", "source": "15"}}),
            # The bot would not show these.
            ("preview", {"preview": {**RERUN["preview"], "source": "F-001"}}),
            ("preview", {"preview": {**RERUN["preview"], "context": PREVIEW["context"]}}),
            ("preview", {"preview": {**RERUN["preview"], "links": PREVIEW["links"]}}),
        ):
            with self.subTest(change):
                self.refused(reason, **{**RERUN, **change})
        # Nothing else may be asked for by this event.
        self.refused("started by", event="workflow_run")

    def test_refuses_another_origin(self):
        other = {"login": "someone"}
        for reason, changes in (
            ("not known", {"path": ".github/workflows/other.yml"}),
            ("not known", {"environment": "production"}),
            ("main", {"head_branch": "feature"}),
            ("main", {"head_repository": {"full_name": "someone/ai-test-flow"}}),
            ("started by", {"actor": other}),
            ("started by", {"triggering_actor": other}),
            ("started by", {"event": "push"}),
        ):
            with self.subTest(changes):
                self.refused(reason, **changes)
        with self.assertRaises(github.Refused):
            self.github.load("other-repository", 1)

    def test_refuses_a_step_that_no_longer_waits(self):
        self.refused("no longer waits", status="completed")
        self.server.add(1)
        self.server.runs[1]["environments"] = ["azure-devops", "other"]
        with self.assertRaisesRegex(github.Refused, "exactly one"):
            self.github.load("ai-test-flow", 1)

    def test_refuses_no_preview_or_two(self):
        for previews in (0, 2):
            self.refused("exactly one preview", previews=previews)

    def test_refuses_a_broken_preview(self):
        missing = {key: value for key, value in PREVIEW.items() if key != "context"}
        for raw in (b"", b"[]", b"\xff", b"{", json.dumps(missing).encode(), json.dumps({**PREVIEW, "extra": "hidden"}).encode(),
                    b" " * (github.MAX_BYTES + 1) + json.dumps(PREVIEW).encode()):
            with self.subTest(raw[:20]):
                self.refused("preview", raw=raw)
        for change in ({"text": 1}, {"text": " "}, {"title": ""}, {"commit": "main"}, {"source": "F-1 <!here>"}, {"kind": "delete"},
                       {"links": []}, {"links": {"Finding": "https://evil.example/"}}, {"links": {"a|b>": PREVIEW["links"]["Finding"]}},
                       {"links": {"Finding": f"https://github.com/{OWNER}/x|y>"}}, {"links": {"Finding": 1}},
                       {"investigate": ["TC-005"]}, {"investigate": "TC-005"}, {**CLOSE, "investigate": ["F-001"]}, {**CLOSE, "investigate": [5]},
                       {**CLOSE, "links": PREVIEW["links"]}, {**CLOSE, "links": {"Retest": f"https://github.com/{OWNER}/ai-test-flow/actions/runs/200"}},
                       {"references": []}, {"references": {"AC-1": "https://evil.example/"}}, {"references": {"the": PREVIEW["links"]["Finding"]}},
                       {"context": "text"}, {"context": [{"title": "x"}]}, {"context": [{"title": "", "folded": False, "items": []}]},
                       {"context": [{"title": "x" * 200, "folded": False, "items": []}]}, {"context": [{"title": "x", "folded": "no", "items": []}]},
                       self.item(name="Log", link="https://evil.example/"), self.item(name="", link=PREVIEW["links"]["Finding"]),
                       self.item(name="Log"), self.item(text=1), self.item(extra="hidden"), self.item()):
            with self.subTest(change):
                self.refused("preview|kind", preview=change)

    def test_answers_with_the_fingerprint(self):
        for state, word in (("approved", "Approved"), ("rejected", "Rejected")):
            self.server.add(1)
            request = self.github.load("ai-test-flow", 1)
            self.github.answer(request, state)
            self.assertEqual(self.server.answers.pop(), (1, {
                "environment_name": "azure-devops", "state": state,
                "comment": f"{word} in Slack by {OWNER}. Fingerprint: {request.fingerprint}"}))
            with self.assertRaises(github.Refused):
                self.github.answer(request, state)

    def test_no_clear_answer_is_not_a_refusal(self):
        self.server.add(1)
        request = self.github.load("ai-test-flow", 1)
        for status in (500, 502, 429, 408):
            self.server.answer_status = status
            with self.assertRaises(github.Unavailable):
                self.github.answer(request, "approved")
        self.server.down = True
        with self.assertRaises(github.Unavailable):
            self.github.waiting()

    def test_reads_the_result(self):
        self.server.add(1)
        self.assertIsNone(self.github.result("ai-test-flow", 1))
        self.server.finish(1, "success")
        self.assertEqual(self.github.result("ai-test-flow", 1), "success")


class Network(unittest.TestCase):
    def test_the_token_does_not_follow_a_redirect(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, self.headers.get("Authorization")))
                self.send_response(302 if self.path == "/zip" else 200)
                self.send_header("Location", "/storage")
                self.end_headers()
                self.wfile.write(b"data")

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with mock.patch.object(github, "API", f"http://127.0.0.1:{server.server_port}"):
            self.assertEqual(github.GitHub("7", KEY).send("GET", "/zip", "t0ken"), (200, b"data"))
        self.assertEqual(seen, [("/zip", "Bearer t0ken"), ("/storage", None)])

    def test_no_connection_is_unavailable(self):
        with mock.patch.object(github, "API", "http://127.0.0.1:1"), self.assertRaises(github.Unavailable):
            github.GitHub("7", KEY).send("GET", "/", "t0ken")


if __name__ == "__main__":
    unittest.main()
