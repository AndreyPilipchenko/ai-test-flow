import base64
import copy
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import publish_bug
from publish_bug import Context, Stop

REPO = "/repos/owner/repo"
TEST_REPO = "/repos/owner/ai-test-flow-tests"
GATE = f"{REPO}/environments/azure-devops"
RULES = f"{GATE}/deployment_protection_rules"
BRANCHES = f"{GATE}/deployment-branch-policies"
RUN_100, RUN_200 = (f"{TEST_REPO}/actions/runs/{number}" for number in (100, 200))
APPROVALS = f"{REPO}/actions/runs/900/approvals"
AGENT_BOT = "ai-test-flow-bot-ap[bot]"
BY_AGENT = {"GITHUB_ACTOR": AGENT_BOT, "GITHUB_TRIGGERING_ACTOR": AGENT_BOT, "GITHUB_EVENT_NAME": "repository_dispatch"}
COMMIT = "c" * 40
IDENTITY = ["-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false"]
ENV = {
    "FINDING": "F-001", "ACTION": "file", "RETEST_RUN": "", "GH_TOKEN": "gh-secret-token",
    "GITHUB_REPOSITORY": "owner/repo", "GITHUB_REPOSITORY_OWNER": "owner", "GITHUB_ACTOR": "owner", "GITHUB_TRIGGERING_ACTOR": "owner",
    "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ID": "900", "GITHUB_SHA": COMMIT, "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_SERVER_URL": "https://github.com",
    "AZURE_DEVOPS_ORG": "secret-org", "AZURE_DEVOPS_PROJECT": "secret-project", "AZURE_DEVOPS_TOKEN": "ado-secret-token",
}
CITE = {"file": "outcomes.json", "quote": "From: agent.private@example.test"}
FINDING = {
    "id": "F-001", "case": "TC-001", "status": "open", "affectedVersion": "v1.0.0", "fixedVersion": "v1.0.1",
    "causes": [{
        "route": "product-defect", "confidence": "confirmed", "summary": "Wrong address",
        "evidence": [{**CITE, "supports": True}], "proof": {"check": "Fixed version passes", "evidence": [CITE]},
    }],
    "ai": {"model": "m", "durationSeconds": 1, "costUsd": 0, "result": "passed"},
}
LATER = {"id": "TC-005", "title": "TC-005: a later test", "outcome": "failed", "errors": ["Received: 5"], "diagnostics": {"healthy": True}}


def evidence(run, version, outcome):
    tests = [{"id": "TC-001", "outcome": outcome, "diagnostics": {"healthy": True}}]
    return {
        "outcomes.json": json.dumps({"version": version, "tests": tests, "note": "From: agent.private@example.test"}),
        "run.json": json.dumps({"githubRun": run, "commit": "main-repository", "testsCommit": f"sha-{run}"}),
        "cases.json": json.dumps([{"id": "TC-001", "status": "automated", "fingerprint": "1a2b3c4d"}]),
    }


def finished_run(run):
    return {"id": int(run), "status": "completed", "event": "workflow_dispatch", "head_branch": "main", "head_sha": f"sha-{run}",
            "path": ".github/workflows/checks.yml", "head_repository": {"full_name": "owner/ai-test-flow-tests"}}


def approval(fingerprint, **values):
    """What GitHub keeps after the approval bot passed on the owner's press."""
    return {"state": "approved", "user": {"login": "ai-test-flow-approvals[bot]"}, "environments": [{"name": "azure-devops"}],
            "comment": f"Approved in Slack by owner. Fingerprint: {fingerprint}", **values}


class Services(BaseHTTPRequestHandler):
    """Stand-in for GitHub and Azure DevOps. It records every change it receives."""

    test: "PublishBug"

    def log_message(self, *_):
        pass

    def reply(self, status, value, **headers):
        content = json.dumps(value).encode()
        self.send_response(status)
        for name, text in headers.items():
            self.send_header(name, text)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def fails(self, on):
        kind, how = self.test.fault
        if kind != on or how in ("drop-after", "alter"):
            return False
        if isinstance(how, int):
            self.reply(how, {"message": "The project secret-project refused it"})
        else:
            self.close_connection = True
        return True

    def apply(self, item, operations):
        for operation in operations:
            if operation["op"] != "add":
                continue
            name = operation["path"].replace("/fields/", "")
            if name == "System.History":
                item["comments"].append(operation["value"])
            else:
                item["fields"][name] = operation["value"]
        item["rev"] += 1

    def answer(self):
        test = self.test
        address = urlsplit(self.path)
        path = unquote(address.path)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "null")
        if path.startswith("/github/"):
            value = test.github.get(path.removeprefix("/github"))
            return self.reply(200, value) if value is not None and self.headers["Authorization"] == "Bearer gh-secret-token" else self.reply(404, {})
        test.requests.append([self.command, self.path, self.headers["Content-Type"], body])
        if self.headers["Authorization"] != f"Basic {base64.b64encode(b':ado-secret-token').decode()}":
            # Like Azure DevOps: a sign-in page, which answers with 200 if somebody follows.
            return self.reply(200, {"workItems": []}) if path == "/azure/sign-in" else self.reply(302, {}, Location="/azure/sign-in")
        base = "/azure/secret-org/secret-project/_apis/wit"
        fault = test.fault[1]
        if path == f"{base}/wiql":
            return self.reply(200, {"workItems": [{"id": item["id"]} for item in test.items]})
        kind = re.search(r"/workitems/\$(Bug|Task)$", path)
        if kind:
            item = {"id": 40 + len(test.items), "rev": 0, "fields": {"System.State": "New", "System.WorkItemType": kind[1]}, "comments": []}
            self.apply(item, body)
            if parse_qs(address.query).get("validateOnly") == ["true"]:
                return self.reply(200, item)
            test.changes.append("create")
            if self.fails("create"):
                return None
            test.items.append(item)
            if fault == "drop-after":
                self.close_connection = True
                return None
            if fault == "alter":
                item["fields"]["System.Title"] = "Something else"
            return self.reply(200, item)
        item = next((item for item in test.items if path.lower().startswith(f"{base}/workitems/{item['id']}")), None)
        if item is None:
            return self.reply(404, {})
        if path.endswith("/comments"):
            return self.reply(200, {"comments": [{"text": text} for text in item["comments"]]})
        if self.command == "PATCH":
            test.before_close()
            expected = next((operation for operation in body if operation["op"] == "test"), {})
            if expected.get("path") != "/rev" or expected.get("value") != item["rev"]:
                return self.reply(412, {})
            test.changes.append("close")
            if self.fails("close"):
                return None
            self.apply(item, body)
            if fault == "alter":
                item["comments"] = []
        return self.reply(200, item)

    do_GET = do_POST = do_PATCH = answer


class PublishBug(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = type("Handler", (Services,), {})
        cls.handler = handler
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="publish-", ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.scratch = Path(temporary.name).resolve()
        self.number = 0
        self.start()

    def start(self):
        """Everything as before a request. Also used between the cases of one test."""
        self.number += 1
        self.handler.test = self
        self.items, self.changes, self.requests, self.fault = [], [], [], (None, None)
        self.before_close = lambda: None
        self.root = self.scratch / str(self.number)
        self.finding = copy.deepcopy(FINDING)
        self.save("finding.json", self.finding)
        self.save("bug.md", '# Transcript shows <private> address\n\nSteps & result:\n1. Send a "transcript"\n')
        self.artifacts = {"100": evidence("100", "v1.0.0", "failed"), "200": evidence("200", "v1.0.1", "passed")}
        for name, text in self.artifacts["100"].items():
            self.save(f"evidence/{name}", text)
        self.github = {
            RUN_100: finished_run("100"),
            RUN_200: finished_run("200"),
            GATE: {
                "can_admins_bypass": False,
                "deployment_branch_policy": {"custom_branch_policies": True, "protected_branches": False},
                "protection_rules": [{"type": "branch_policy"}],
            },
            RULES: {"custom_deployment_protection_rules": [{"enabled": True, "app": {"slug": "ai-test-flow-approvals"}}]},
            BRANCHES: {"branch_policies": [{"name": "main", "type": "branch"}]},
        }
        address = f"http://127.0.0.1:{self.server.server_port}"
        self.context = Context(self.root, str(self.scratch / "none"), f"{address}/github", f"{address}/azure", dict(ENV), self.download)

    def download(self, run, folder):
        if run not in self.artifacts:
            raise OSError("no artifact")
        for name, text in self.artifacts[run].items():
            (folder / name).write_bytes(text.encode())

    def save(self, path, value):
        file = self.root / "findings" / "F-001" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes((value if isinstance(value, str) else json.dumps(value)).encode())

    def save_finding(self, **values):
        self.save("finding.json", {**self.finding, **values})

    def env(self, **values):
        self.context.env.update(values)

    def preview(self):
        return publish_bug.preview(self.context)

    def write(self):
        return publish_bug.write(self.context)

    def approve_and_write(self):
        self.github[APPROVALS] = [approval(self.preview().fingerprint)]
        return self.write()

    def refused(self, reason):
        with self.assertRaisesRegex(Stop, re.compile(reason, re.DOTALL)):
            self.preview()
        self.assertEqual(self.changes, [])

    def prepare_close(self):
        fields = {"System.State": "New", "System.WorkItemType": "Bug", "System.Tags": "other; ai-test-flow-F-001", "System.Title": "Edited by a person"}
        self.items = [{"id": 40, "rev": 5, "fields": fields, "comments": []}]
        self.save_finding(status="filed")
        self.env(ACTION="close", RETEST_RUN="200")

    def prepare_task(self):
        cause = {**self.finding["causes"][0], "route": "unknown", "confidence": "probable", "summary": "Too little evidence"}
        del cause["proof"]
        self.finding["causes"] = [cause]
        self.save("finding.json", self.finding)
        (self.root / "findings" / "F-001" / "bug.md").unlink()
        self.save("task.md", "# Find out why <it> fails\n\nMissing:\n- A log\n")
        self.env(ACTION="task")

    def each(self, cases):
        """Runs every case from the same start."""
        for name, *values in cases:
            with self.subTest(name):
                self.start()
                yield values

    # File

    def test_file_the_preview_shows_the_exact_text_and_writes_nothing(self):
        shown = self.preview()
        self.assertEqual(shown.title, "Transcript shows <private> address")
        self.assertEqual(shown.text, 'Steps & result:\n1. Send a "transcript"\n\nFinding: F-001\nTest case: TC-001\nAffected version: v1.0.0\n'
                                     "Test run: https://github.com/owner/ai-test-flow-tests/actions/runs/100")
        self.assertEqual((self.changes, self.requests), ([], []))

    def test_file_creates_one_bug_that_equals_the_preview(self):
        receipt = self.approve_and_write()
        self.assertEqual((receipt["result"], receipt["workItem"], self.changes), ("written", 40, ["create"]))
        self.assertEqual(self.items[0]["fields"]["System.Title"], "Transcript shows <private> address")
        self.assertTrue(self.items[0]["fields"]["Microsoft.VSTS.TCM.ReproSteps"].startswith("Steps &amp; result:<br>1. Send a &quot;transcript&quot;"))
        # Azure DevOps checks the fields before the bug is created.
        self.assertEqual([request[1].split("/_apis/wit/")[1] for request in self.requests], [
            "wiql?api-version=7.1", "workitems/$Bug?validateOnly=true&api-version=7.1", "workitems/$Bug?api-version=7.1", "workitems/40?api-version=7.1"])

    def test_file_a_second_approved_request_creates_no_second_bug(self):
        self.approve_and_write()
        again = self.approve_and_write()
        self.assertEqual((self.changes, again["result"], again["workItem"], again["alreadyExisted"]), (["create"], "written", 40, True))

    def test_file_text_that_azure_devops_stores_in_its_own_way_is_the_same_text(self):
        self.save("bug.md", "# Title größer\n\nA &lt; &amp;lt; <b>  two  spaces\n\n\u201cquoted\u201d \U0001f600\n")
        self.approve_and_write()
        fields = self.items[0]["fields"]
        name = "Microsoft.VSTS.TCM.ReproSteps"
        fields[name] = f"<div>{fields[name]}</div>".replace("  ", "&nbsp; ").replace("<br>", "<BR />").replace("\u201c", "&#8220;")
        self.assertTrue(self.approve_and_write()["alreadyExisted"])

    def test_file_an_existing_bug_with_other_text_stops_the_request(self):
        self.approve_and_write()
        self.items[0]["fields"]["System.Title"] = "Edited by a person"
        receipt = self.approve_and_write()
        self.assertEqual((receipt["result"], len(self.changes)), ("not-written", 1))
        self.assertRegex(receipt["reason"], "40 .*different text")

    def test_file_a_bug_of_finding_f_0011_is_not_mistaken_for_f_001(self):
        self.items = [{"id": 39, "rev": 1, "fields": {"System.WorkItemType": "Bug", "System.Tags": "ai-test-flow-F-0011"}, "comments": []}]
        self.assertFalse(self.approve_and_write()["alreadyExisted"])
        self.assertEqual(self.changes, ["create"])

    def test_file_the_result_after_a_problem_without_a_retry(self):
        for how, result, item in self.each((
            ("the connection breaks", "drop", "uncertain", None),
            ("the server fails", 503, "uncertain", None),
            ("the server gives up waiting", 408, "uncertain", None),
            ("the answer is lost after creating", "drop-after", "uncertain", None),
            ("the stored bug differs from the preview", "alter", "uncertain", 40),
            ("Azure DevOps refuses", 400, "not-written", None),
        )):
            self.fault = ("create", how)
            receipt = self.approve_and_write()
            self.assertEqual((receipt["result"], receipt["workItem"], self.changes), (result, item, ["create"]))

    def test_file_after_a_lost_answer_asking_again_finds_the_bug(self):
        self.fault = ("create", "drop-after")
        self.approve_and_write()
        self.fault = (None, None)
        receipt = self.approve_and_write()
        self.assertEqual((receipt["result"], receipt["workItem"], len(self.changes)), ("written", 40, 1))

    # Close

    def test_close_closes_the_bug_with_a_note_and_keeps_other_edits(self):
        self.prepare_close()
        receipt = self.approve_and_write()
        self.assertEqual((receipt["result"], receipt["workItem"]), ("written", 40))
        self.assertEqual((self.items[0]["fields"]["System.State"], self.items[0]["fields"]["System.Title"]), ("Done", "Edited by a person"))
        self.assertRegex(self.items[0]["comments"][0], r"v1\.0\.1.*actions/runs/200")

    def test_close_writes_nothing_when_the_bug_is(self):
        def field(name, value):
            return lambda: self.items[0]["fields"].update({name: value})

        def edited():
            self.before_close = lambda: self.items[0].update(rev=6)

        for change, reason in self.each((
            ("already closed", field("System.State", "Done"), "already Done"),
            ("removed", field("System.State", "Removed"), "Removed"),
            ("of another finding", field("System.Tags", "ai-test-flow-F-002"), "exactly one bug.*found 0"),
            ("a task", field("System.WorkItemType", "Task"), "exactly one bug.*found 0"),
            ("one of two", lambda: self.items.append({**copy.deepcopy(self.items[0]), "id": 41}), "exactly one bug.*found 2"),
            ("edited at the same moment", edited, "412"),
        )):
            self.prepare_close()
            change()
            receipt = self.approve_and_write()
            self.assertEqual((receipt["result"], self.changes), ("not-written", []))
            self.assertRegex(receipt["reason"], reason)

    def test_close_the_result_is_uncertain_when(self):
        for (how,) in self.each((("the closing note is missing", "alter"), ("the connection breaks", "drop"))):
            self.prepare_close()
            self.fault = ("close", how)
            self.assertEqual((self.approve_and_write()["result"], self.changes), ("uncertain", ["close"]))

    # Several tests with one cause

    def add_case(self, retest="passed", status="automated"):
        """A second test with the same cause, in the failed run and in the retest."""
        for run, outcome, state in (("100", "failed", "automated"), ("200", retest, status)):
            files = self.artifacts[run]
            outcomes, cases = json.loads(files["outcomes.json"]), json.loads(files["cases.json"])
            if outcome:
                outcomes["tests"].append({"id": "TC-002", "outcome": outcome, "errors": [] if outcome == "passed" else ["Received: 500 again"], "diagnostics": {"healthy": True}})
            if state:
                cases.append({"id": "TC-002", "status": state})
            files |= {"outcomes.json": json.dumps(outcomes), "cases.json": json.dumps(cases)}
        self.finding["alsoCases"] = [{"case": "TC-002", "file": "outcomes.json", "quote": "Received: 500 again", "line": 1}]
        self.save("evidence/outcomes.json", self.artifacts["100"]["outcomes.json"])
        self.save("finding.json", self.finding)

    def test_file_the_bug_names_every_test_of_the_finding_and_the_owner_sees_its_quote(self):
        self.add_case()
        shown = self.preview()
        self.assertIn("Test case: TC-001\nOther tests with this cause: TC-002\n", shown.text)
        [section] = [section for section in json.loads(shown.content)["context"] if section["title"] == "Same cause: TC-002"]
        self.assertEqual(section["items"][0]["quote"], "Received: 500 again")
        self.assertTrue(section["items"][0]["link"].endswith("evidence/outcomes.json#L1"))

    def test_close_every_test_of_the_finding_passed(self):
        self.add_case()
        self.prepare_close()
        self.assertEqual(self.approve_and_write()["result"], "written")

    def test_close_refused_when_another_test_of_the_finding(self):
        for retest, status, reason in self.each((
            ("failed", "failed", "automated", "TC-002 did not pass"),
            ("is missing", None, None, "TC-002 did not pass"),
            ("was outdated", "passed", "outdated", "TC-002 was outdated"),
            ("has no recorded state", "passed", None, "TC-002 was up to date"),
        )):
            self.add_case(retest, status)
            self.prepare_close()
            self.refused(reason)

    # Task

    def test_task_the_preview_shows_the_exact_text_and_writes_nothing(self):
        self.prepare_task()
        shown = self.preview()
        self.assertEqual(shown.title, "Find out why <it> fails")
        self.assertEqual(shown.text, "Missing:\n- A log\n\nFinding: F-001\nTest case: TC-001\nTested version: v1.0.0\n"
                                     "Test run: https://github.com/owner/ai-test-flow-tests/actions/runs/100")
        self.assertEqual((json.loads(shown.content)["kind"], self.changes), ("create-task", []))

    def test_task_creates_one_task_that_equals_the_preview_and_never_a_second_one(self):
        self.prepare_task()
        # A bug with the same tag is no task.
        self.items = [{"id": 39, "rev": 1, "fields": {"System.WorkItemType": "Bug", "System.Tags": "ai-test-flow-F-001"}, "comments": []}]
        receipt = self.approve_and_write()
        self.assertEqual([receipt[name] for name in ("action", "result", "workItem", "alreadyExisted")], ["task", "written", 41, False])
        fields = self.items[1]["fields"]
        self.assertEqual((fields["System.WorkItemType"], fields["System.Title"]), ("Task", "Find out why <it> fails"))
        self.assertTrue(fields["System.Description"].startswith("Missing:<br>- A log"))
        again = self.approve_and_write()
        self.assertEqual((self.changes, again["workItem"], again["alreadyExisted"]), (["create"], 41, True))

    def test_task_a_stored_task_that_differs_from_the_preview_is_uncertain(self):
        self.prepare_task()
        self.fault = ("create", "alter")
        receipt = self.approve_and_write()
        self.assertEqual((receipt["result"], receipt["workItem"]), ("uncertain", 40))
        self.assertTrue(receipt["reason"].startswith("Task 40"))

    def test_task_refused_with_a_receipt_a_retest_run_or_a_known_cause(self):
        self.env(ACTION="task")
        self.refused("only for an unknown cause")
        self.prepare_task()
        self.save("receipts/task.json", {"result": "written", "workItem": 40})
        self.refused("already has task 40")
        shutil.rmtree(self.root / "findings" / "F-001" / "receipts")
        self.env(RETEST_RUN="200")
        self.refused("only when closing")
        self.env(RETEST_RUN="", ACTION="file")
        self.refused("cause of F-001 is unknown")

    def test_task_the_agent_bot_may_ask_for_a_draft_but_not_to_close_a_bug(self):
        self.prepare_task()
        self.env(**BY_AGENT)
        self.assertEqual(self.approve_and_write()["result"], "written")
        self.env(ACTION="close", RETEST_RUN="200")
        with self.assertRaisesRegex(Stop, "owner"):
            self.preview()

    # Other failures in the retest

    def retest_also(self, test, status="automated"):
        """Another test in the retest, which this finding does not name."""
        files = self.artifacts["200"]
        outcomes, cases = json.loads(files["outcomes.json"]), json.loads(files["cases.json"])
        outcomes["tests"] += [test] if test else []
        files |= {"outcomes.json": json.dumps(outcomes), "cases.json": json.dumps([*cases, {"id": "TC-005", "status": status}])}
        self.prepare_close()

    def other_finding(self, values=None, test=None, version="v1.0.1"):
        """A finding on main that describes the failure of TC-005."""
        folder = self.root / "findings" / "F-002"
        (folder / "evidence").mkdir(parents=True)
        (folder / "finding.json").write_text(json.dumps({"id": "F-002", "case": "TC-005", "status": "open", "causes": [], **(values or {})}))
        (folder / "evidence" / "outcomes.json").write_text(json.dumps({"version": version, "tests": [{**LATER, **(test or {})}]}))

    def shown_sections(self):
        shown = self.preview()
        content = json.loads(shown.content)
        return shown.text, content["context"], content["investigate"]

    def test_close_no_warning_when_a_test_outside_the_finding(self):
        for test, status in self.each((
            ("passed", {**LATER, "outcome": "passed", "errors": []}, "automated"),
            ("has no automated test yet", None, "planned"),
        )):
            self.retest_also(test, status)
            self.assertNotIn("TC-005", self.preview().content)

    def test_close_names_the_finding_when_another_failure_is_described(self):
        for (values,) in self.each((
            ("by its case", {}),
            ("as one of several tests", {"case": "TC-009", "alsoCases": [{"case": "TC-005"}]}),
        )):
            self.retest_also(LATER)
            self.other_finding(values)
            text, sections, investigate = self.shown_sections()
            self.assertEqual(investigate, [])
            self.assertIn("\nNot part of this bug: TC-005 failed, see F-002\n", text)
            self.assertEqual(sections[0]["title"], "TC-005 also failed. F-002 describes it")
            self.assertRegex(sections[0]["items"][0]["link"], r"owner/repo/blob/c{40}/findings/F-002/finding\.json$")

    def test_close_warns_first_and_in_the_closing_note_when_a_test_outside_the_finding(self):
        for test, other in self.each((
            ("failed", LATER, None),
            ("failed with another error than its finding", LATER, {"test": {"errors": ["Received: 6"]}}),
            ("failed with one more error than its finding", {**LATER, "errors": ["Received: 5", "Received: 6"]}, {}),
            ("failed without an error text, like its finding", {**LATER, "errors": []}, {"test": {"errors": []}}),
            ("failed, and its finding is about another version", LATER, {"version": "v1.0.0"}),
            ("failed, and only the evidence of another finding shows it", LATER, {"values": {"case": "TC-009"}}),
        )):
            self.retest_also(test)
            if other is not None:
                self.other_finding(**other)
            text, sections, investigate = self.shown_sections()
            self.assertEqual(investigate, ["TC-005"])
            self.assertIn("\nNot part of this bug: TC-005 failed, no finding yet\n", text)
            self.assertEqual((sections[0]["title"], sections[0]["folded"]), ("Warning: TC-005 also failed, and no finding describes it", False))
            self.assertRegex(sections[0]["items"][0]["text"], "Approve only if this is a different problem.*Investigate.*TC-005")
            self.assertEqual(self.approve_and_write()["result"], "written")
            self.assertIn("TC-005 failed, no finding yet", self.items[0]["comments"][0])

    def test_close_the_warning_shows_the_error_and_its_test_run(self):
        self.retest_also(LATER)
        quote = self.shown_sections()[1][0]["items"][1]
        self.assertEqual(quote["quote"], "Received: 5")
        self.assertTrue(quote["link"].endswith("owner/ai-test-flow-tests/actions/runs/200"))

    def test_close_warns_when_a_test_ended_differently_or_has_no_result(self):
        self.retest_also({**LATER, "outcome": "timeout"})
        text, _, investigate = self.shown_sections()
        self.assertIn("TC-005 ended with timeout, no finding yet", text)
        self.assertEqual(investigate, ["TC-005"])
        self.start()
        self.retest_also(None, "error")
        text, sections, investigate = self.shown_sections()
        self.assertIn("TC-005 has no result, no finding yet", text)
        # The agent needs a result to explain.
        self.assertEqual(investigate, [])
        self.assertIn("no result to analyse", sections[0]["items"][0]["text"])

    def test_close_refused_when_the_check_of_the_application_failed_in_the_retest(self):
        self.retest_also({**LATER, "id": None, "title": "The app is healthy"})
        self.refused("application was not healthy in run 200")

    # Refusals

    def test_file_the_preview_refuses(self):
        def edit(address, **values):
            return lambda: self.github[address].update(values)

        def moved():
            self.github[f"{REPO}/actions/runs/100"] = self.github.pop(RUN_100)

        def two_problems():
            self.finding["causes"][0]["summary"] = ""
            self.finding["causes"][0]["evidence"][0]["quote"] = "made up by somebody"
            self.save("finding.json", self.finding)

        def rules():
            return self.github[RULES]["custom_deployment_protection_rules"]

        for change, reason in self.each((
            ("another branch", lambda: self.env(GITHUB_REF="refs/heads/bot/x"), "main"),
            ("another bot as starter", lambda: self.env(GITHUB_ACTOR="bot[bot]", GITHUB_TRIGGERING_ACTOR="bot[bot]", GITHUB_EVENT_NAME="repository_dispatch"), "owner"),
            ("the agent bot starting it by hand", lambda: self.env(GITHUB_ACTOR=AGENT_BOT, GITHUB_TRIGGERING_ACTOR=AGENT_BOT), "owner"),
            ("the owner through another event", lambda: self.env(GITHUB_EVENT_NAME="repository_dispatch"), "owner"),
            ("the bot as re-runner", lambda: self.env(GITHUB_TRIGGERING_ACTOR="bot[bot]"), "owner"),
            ("a path as finding", lambda: self.env(FINDING="../F-001"), "FINDING"),
            ("a line break after the finding", lambda: self.env(FINDING="F-001\n"), "FINDING"),
            ("an unknown finding", lambda: self.env(FINDING="F-999"), "F-999"),
            ("an unknown action", lambda: self.env(ACTION="delete"), "ACTION"),
            ("a retest run when filing", lambda: self.env(RETEST_RUN="200"), "only when closing"),
            ("a finding that fails its check", lambda: self.save_finding(ai=None), "AI run"),
            ("a finding with two problems", two_problems, r"F-001 fails the finding check: cause 1: summary is missing; cause 1: quote not found in outcomes\.json$"),
            ("a finding without a product defect", lambda: self.save_finding(causes=[{**self.finding["causes"][0], "route": "environment"}]), "product defect"),
            ("a finding with the id of another", lambda: self.save_finding(id="F-002"), "id does not match"),
            ("a finding that already has a receipt", lambda: self.save("receipts/file.json", {"result": "written", "workItem": 40}), "bug 40"),
            ("evidence that differs from the real run", lambda: self.artifacts.update({"100": evidence("100", "v1.0.0", "error")}), "differs"),
            ("evidence that no longer exists", lambda: self.artifacts.pop("100"), "evidence"),
            ("a run of a branch", edit(RUN_100, head_branch="bot/x"), "main"),
            ("a run of the main repository", moved, "404"),
            ("a run of a fork", edit(RUN_100, head_repository={"full_name": "other/repo"}), "main"),
            ("a run of a pull request", edit(RUN_100, event="pull_request"), "main"),
            ("a run of another workflow", edit(RUN_100, path=".github/workflows/x.yml"), "main"),
            ("an unfinished run", edit(RUN_100, status="in_progress"), "main"),
            ("evidence from another commit", edit(RUN_100, head_sha="other"), "commit"),
            ("a token in the bug text", lambda: self.save("bug.md", "# Title\n\naccess-token: abcdef123456\n"), "secret"),
            ("a known secret in the bug text", lambda: self.save("bug.md", "# Title\n\nThe value ado-secret-token\n"), "secret"),
            ("a gate that admins can skip", edit(GATE, can_admins_bypass=True), "gate"),
            ("a gate with the owner as second approver", lambda: self.github[GATE]["protection_rules"].append({"type": "required_reviewers"}), "gate"),
            ("a gate without the approval bot", edit(RULES, custom_deployment_protection_rules=[]), "gate"),
            ("a gate whose approval bot is switched off", lambda: rules()[0].update(enabled=False), "gate"),
            ("a gate with another app", lambda: rules().append({"enabled": True, "app": {"slug": "other"}}), "gate"),
            ("a gate open to other branches", lambda: self.github[BRANCHES]["branch_policies"].append({"name": "bot/*"}), "gate"),
            ("a gate for every branch", edit(GATE, deployment_branch_policy=None), "gate"),
        )):
            change()
            self.refused(reason)

    def test_close_the_preview_refuses(self):
        def cases(text):
            return lambda: self.artifacts["200"].update({"cases.json": text})

        for change, reason in self.each((
            ("no retest run", lambda: self.env(RETEST_RUN=""), "RETEST_RUN"),
            ("a rerun as retest", lambda: self.github[RUN_200].update(event="workflow_run", path=".github/workflows/rerun.yml"), "rerun"),
            ("a second attempt as retest", lambda: self.github[RUN_200].update(run_attempt=2), "attempt"),
            ("a failed retest", lambda: self.artifacts.update({"200": evidence("200", "v1.0.1", "failed")}), "did not pass"),
            ("a retest in which the case was outdated", cases('[{"id":"TC-001","status":"outdated","fingerprint":"1a2b3c4d"}]'), "TC-001 was outdated"),
            ("a retest whose evidence lists other cases", cases("[]"), "does not say"),
            ("a retest without case statuses", lambda: self.artifacts["200"].pop("cases.json"), "does not say"),
            ("a retest without the case", lambda: self.artifacts["200"].update({"outcomes.json": '{"version":"v1.0.1","tests":[]}'}), "did not pass"),
            ("a retest on the affected version", lambda: self.artifacts.update({"200": evidence("200", "v1.0.0", "passed")}), r"v1\.0\.1"),
            ("a finding without a fixed version", lambda: self.save_finding(status="filed", fixedVersion=None), "fixedVersion"),
            ("the agent bot as starter", lambda: self.env(**BY_AGENT), "owner"),
            ("a finding that is already closed", lambda: self.save("receipts/close.json", {"result": "written", "workItem": 40}), "already closed"),
        )):
            self.prepare_close()
            change()
            self.refused(reason)

    # Approval and receipt

    def test_write_refuses_text_that_changed_after_the_preview(self):
        self.github[APPROVALS] = [approval(self.preview().fingerprint)]
        self.save("bug.md", "# Another title\n\nOther text\n")
        receipt = self.write()
        self.assertEqual((receipt["result"], self.requests), ("not-written", []))
        self.assertIn("changed after the preview", receipt["reason"])

    def test_write_refuses(self):
        for (approvals,) in self.each((
            ("no approval", []),
            ("a rejection", [{"state": "rejected"}]),
            ("an approval by someone else", [{"user": {"login": "bot[bot]"}}]),
            ("an approval by the owner without the bot", [{"user": {"login": "owner"}}]),
            ("an approval of another environment", [{"environments": [{"name": "other"}]}]),
            ("two approvals", [{}, {}]),
        )):
            fingerprint = self.preview().fingerprint
            self.github[APPROVALS] = [approval(fingerprint, **values) for values in approvals]
            with self.assertRaisesRegex(Stop, "not approved"):
                self.write()
            self.assertEqual(self.requests, [])

    def test_write_refuses_the_comment(self):
        for comment in (None, "Approved in Slack by owner.", f"Approved in Slack by owner. Fingerprint: {'0' * 64}"):
            with self.subTest(comment):
                self.github[APPROVALS] = [approval("", comment=comment)]
                receipt = self.write()
                self.assertEqual((receipt["result"], self.requests), ("not-written", []))
                self.assertIn("changed after the preview", receipt["reason"])

    def test_write_refuses_without_the_azure_devops_settings(self):
        self.env(AZURE_DEVOPS_TOKEN="")
        receipt = self.approve_and_write()
        self.assertEqual((receipt["result"], self.requests), ("not-written", []))
        self.assertIn("AZURE_DEVOPS_TOKEN must be set", receipt["reason"])

    def test_receipt_names_approver_runs_commit_and_fingerprint(self):
        receipt = self.approve_and_write()
        started = datetime.fromisoformat(receipt.pop("writeStartedAt"))
        self.assertLess(abs((datetime.now(UTC) - started).total_seconds()), 60)
        self.assertEqual(receipt, {
            "finding": "F-001", "action": "file", "result": "written", "reason": None, "workItem": 40, "alreadyExisted": False,
            "fingerprint": self.preview().fingerprint, "approvedBy": "owner", "approvalRun": "https://github.com/owner/repo/actions/runs/900",
            "testRun": "https://github.com/owner/ai-test-flow-tests/actions/runs/100", "commit": COMMIT,
        })

    def test_receipt_contains_no_secret_and_no_project_address_also_after_errors(self):
        self.fault = ("create", 400)
        refused = self.approve_and_write()
        self.env(AZURE_DEVOPS_TOKEN="wrong-secret-token")
        sign_in = self.approve_and_write()
        self.assertEqual((sign_in["result"], sign_in["reason"]), ("not-written", "Azure DevOps answered HTTP 302"))
        for receipt in (refused, sign_in):
            self.assertNotRegex(json.dumps(receipt), r"secret-org|secret-project|secret-token|dev\.azure")

    # Preview file

    def test_preview_file_has_the_fields_of_the_contract_and_its_fingerprint_covers_every_byte(self):
        self.save("evidence/spec.md", "# SPEC-001: Privacy\n\n- **AC-1:** No private address\n")
        self.save("evidence/test-cases.md", "# Cases\n\n| TC-001 | Private | AC-1 |\n")
        self.save("evidence/logs/rails.log", "first line\r\nsecond line größer\r\n")
        cause = self.finding["causes"][0]
        cause["summary"] = "Breaks AC-1 größer"
        cause["evidence"].append({"file": "logs/rails.log", "quote": "first line\nsecond", "supports": False})
        self.finding["doubts"] = ["The raw email is missing"]
        self.save("finding.json", self.finding)
        shown = self.preview()
        self.assertEqual(shown.fingerprint, hashlib.sha256(shown.content.encode()).hexdigest())
        self.assertEqual(self.preview().content, shown.content)
        file = json.loads(shown.content)
        self.assertEqual(sorted(file), ["commit", "context", "investigate", "kind", "links", "references", "source", "text", "title"])
        self.assertEqual((file["kind"], file["source"], file["commit"]), ("file-bug", "F-001", COMMIT))
        page = f"https://github.com/owner/repo/blob/{COMMIT}/findings/F-001"
        self.assertEqual(file["references"], {
            "AC-1": f"{page}/evidence/spec.md?plain=1#L3", "TC-001": f"{page}/evidence/test-cases.md?plain=1#L3",
            "SPEC-001": f"{page}/evidence/spec.md", "F-001": f"{page}/finding.json",
        })
        self.assertEqual([(section["title"], section["folded"]) for section in file["context"]], [
            ("Cause 1: Product defect, confirmed", False), ("Why it is confirmed", False), ("Speaks for it: 1", True), ("Speaks against it: 1", True),
            ("Remaining doubts: 1", True), ("Logs", True), ("Other evidence", True),
        ])
        self.assertEqual(file["context"][3]["items"][0], {"text": "", "quote": "first line\nsecond", "name": "rails.log, line 1", "link": f"{page}/evidence/logs/rails.log#L1"})
        for section in file["context"]:
            for item in section["items"]:
                self.assertEqual(sorted(item), ["link", "name", "quote", "text"])

    def test_close_the_preview_names_the_retest_and_needs_no_bug_number(self):
        self.prepare_close()
        file = json.loads(self.preview().content)
        self.assertEqual((file["kind"], file["title"]), ("close-bug", "Close the bug of F-001"))
        self.assertTrue(file["links"]["Retest"].endswith("ai-test-flow-tests/actions/runs/200"))

    # Drafts

    def git(self, cwd, *arguments, text=None):
        done = subprocess.run(["git", *IDENTITY, *arguments], cwd=cwd, input=text, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def make_draft(self, change=lambda folder, work: None):
        """A draft on a bot branch, in a real Git repository. The checkout in root is main."""
        work, checkout = (self.scratch / f"{name}-{self.number}" for name in ("work", "checkout"))
        work.mkdir()
        (work / "README.md").write_text("main\n")
        self.git(work, "init", "-q", "-b", "main")
        self.git(work, "add", ".")
        self.git(work, "commit", "-qm", "main")
        self.git(self.scratch, "clone", "-q", str(work), str(checkout))
        self.git(work, "switch", "-qc", "bot/finding-f-002")
        folder = work / "findings" / "F-002"
        shutil.copytree(self.root / "findings" / "F-001", folder)
        (folder / "finding.json").write_text(json.dumps({**self.finding, "id": "F-002"}))
        change(folder, work)
        self.git(work, "add", "-A")
        self.git(work, "commit", "-qm", "draft", "--allow-empty")
        self.context.root, self.context.repository_url = checkout, str(work)
        self.env(FINDING="F-002")
        return self.git(work, "rev-parse", "HEAD")

    def test_draft_files_the_bug_of_a_draft_that_is_only_on_a_bot_branch(self):
        head = self.make_draft()
        shown = self.preview()
        self.assertEqual(json.loads(shown.content)["commit"], head)
        self.assertIn("Finding: F-002", shown.text)
        receipt = self.approve_and_write()
        self.assertEqual((receipt["result"], receipt["commit"]), ("written", head))
        self.assertIn("ai-test-flow-F-002", self.items[0]["fields"]["System.Tags"])

    def test_draft_the_agent_bot_may_ask_for_it(self):
        self.make_draft()
        self.env(**BY_AGENT)
        self.assertEqual(self.approve_and_write()["result"], "written")

    def test_draft_a_new_commit_after_the_message_stops_the_write(self):
        self.make_draft()
        self.github[APPROVALS] = [approval(self.preview().fingerprint)]
        work = Path(self.context.repository_url)
        (work / "findings" / "F-002" / "bug.md").write_text("# Other\n\nOther text\n")
        self.git(work, "commit", "-qam", "later")
        self.assertIn("changed after the preview", self.write()["reason"])
        self.assertEqual(self.requests, [])

    def test_draft_refuses(self):
        def put(path, text="x"):
            def change(folder, work):
                file = (folder if path.startswith(("receipts", "evidence")) else work) / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(text)
            return change

        for change, reason in self.each((
            ("a file outside its folder", put("README.md", "changed\n"), "outside"),
            ("a file of another finding", put("findings/F-003/x.md"), "outside"),
            ("a deleted file of main", lambda _, work: (work / "README.md").unlink(), "outside"),
            ("a receipt", put("receipts/file.json", "{}"), "receipt"),
            ("a file name that could be misread", put("evidence/a b.md"), "ordinary"),
            ("too much data", put("evidence/big.log", "x" * 21_000_000), "large"),
        )):
            self.make_draft(change)
            self.refused(reason)

    def test_draft_refuses_anything_but_ordinary_files(self):
        for (mode,) in self.each((("a link", "120000"), ("a program", "100755"), ("another repository", "160000"))):
            self.make_draft()
            work = Path(self.context.repository_url)
            item = self.git(work, "rev-parse", "HEAD") if mode == "160000" else self.git(work, "hash-object", "-w", "--stdin", text="finding.json")
            self.git(work, "update-index", "--add", "--cacheinfo", f"{mode},{item},findings/F-002/evidence/extra")
            self.git(work, "commit", "-qm", "x")
            self.refused("ordinary")


if __name__ == "__main__":
    unittest.main()
