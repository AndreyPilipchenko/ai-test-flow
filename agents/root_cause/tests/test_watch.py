import io
import json
import shutil
import subprocess
import threading
import unittest
import unittest.mock
import zipfile
from pathlib import Path

import settings
from root_cause import graph, group, rewrite, start, watch  # this makes the files of the bot importable
from inbox import Inbox  # isort: skip
from model import Cancelled
from root_cause.tests.samples import DOWN, ERROR, write_config, write_json, write_run
from root_cause.tests.test_graph import FakeModel, cause, proposal, review
from root_cause.tests.test_start import SECRET, Folders

OLD, RUN = 100, 200


class FakeDrafts:
    """Publishing, without GitHub."""

    def __init__(self):
        self.published, self.error = [], None

    def publish(self, draft, finding, action, earlier=()):
        if self.error:
            raise self.error
        self.published.append((finding, action))
        self.earlier = list(earlier)


class FakeRequests:
    """GitHub's answers about the requests for a bug or task."""

    def __init__(self):
        self.runs = {}

    def add(self, number, fingerprint, state="rejected", finding="F-001", login="ai-test-flow-approvals[bot]", status="completed", path=".github/workflows/publish.yml"):
        run = {"status": status, "path": path, "display_title": f"Publish bug: file {finding}"}
        comment = f"{str(state).capitalize()} in Slack by owner. Fingerprint: {fingerprint}"
        self.runs[number] = run, [{"state": state, "comment": comment, "user": {"login": login}, "environments": [{"name": "azure-devops"}]}] if state else []

    def actions(self, repository, path):
        assert repository == "ai-test-flow"
        _, number, *rest = path.split("/")
        return json.dumps(self.runs[int(number)][1 if rest == ["approvals"] else 0]).encode()


class FakeGitHub:
    """GitHub's answers about the test runs."""

    def __init__(self):
        self.owner, self.runs, self.files, self.expired, self.error = "owner", {}, {}, set(), None

    def add(self, number, folder=None, **changes):
        self.runs[number] = {"id": number, "conclusion": "failure", "status": "completed", "event": "workflow_dispatch", "head_branch": "main",
                             "path": ".github/workflows/checks.yml", "head_sha": "", "head_repository": {"full_name": "owner/ai-test-flow-tests"}, **changes}  # fmt: skip
        if folder:
            file = io.BytesIO()
            with zipfile.ZipFile(file, "w") as archive:
                for path in folder.rglob("*"):
                    if path.is_file():
                        archive.write(path, path.relative_to(folder).as_posix())
            self.files[number] = file.getvalue()

    def actions(self, repository, path):
        if self.error:
            raise self.error
        assert repository == "ai-test-flow-tests"
        parts = path.split("?")[0].split("/")
        if parts[0] == "workflows":
            return json.dumps({"workflow_runs": sorted(self.runs.values(), key=lambda run: -run["id"])}).encode()
        number = int(parts[1])
        if parts[0] == "artifacts":
            return self.files[number]
        if parts[2:]:
            found = [{"id": number, "expired": number in self.expired, "size_in_bytes": 1000}] if number in self.files else []
            return json.dumps({"artifacts": found}).encode()
        return json.dumps(self.runs[number]).encode()


class WatchTest(Folders):
    def setUp(self):
        super().setUp()
        self.git("init", "-q", "-b", "main")
        (self.root / ".gitignore").write_text("/agent-runs/\n/ai-test-flow-tests/\n.env\n")
        self.push("main")
        self.github, self.drafts, self.requests = FakeGitHub(), FakeDrafts(), FakeRequests()
        self.answers, self.started = [], []
        self.replace(start, "run_container", self.container)
        self.replace(watch, "fetch", lambda folder: None)
        self.github.add(OLD)
        self.watcher = self.new_watcher()
        self.watcher.poll()
        # In reality made by show_alive.
        (self.root / "agent-runs" / "inbox").mkdir()

    def new_watcher(self):
        return watch.Watcher(self.github, self.drafts, self.requests)

    def configure(self, **changes):
        """The owner changes the configuration file while the watcher runs."""
        write_config(self.root, **changes)
        self.replace(settings, "FILE", self.root / "config.toml")

    def git(self, *arguments):
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.test", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", "-C", self.root, *identity, *arguments], check=True, capture_output=True, text=True).stdout.strip()

    def push(self, branch):
        self.git("add", ".")
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        self.git("update-ref", f"refs/remotes/origin/{branch}", "HEAD")

    def container(self, evidence, output, arguments, module="", analyses=1):
        self.started.append(arguments)
        shared = self.answers
        if module != "root_cause.group":
            model = FakeModel()
            model.answers = shared
            part = {"root_cause.graph": graph, "root_cause.rewrite": rewrite}[module]
            part.main([*arguments, "--evidence", str(evidence), "--output", str(output / "F-001")], model)
            self.model = model
            return

        def make(budget, limit):
            model = FakeModel()
            model.answers = shared
            return model

        group.main([*arguments, "--evidence", str(evidence), "--output", str(output)], make)

    def evidence(self, number=RUN, change=None, cases=("TC-001",), health="passed", **options):
        folder = self.root / "downloads" / str(number)
        write_run(folder, commit=self.commit, **options)
        info = json.loads((folder / "run.json").read_text())
        write_json(folder / "run.json", {**info, "githubRun": str(number)})
        if (folder / "outcomes.json").is_file():
            outcomes = json.loads((folder / "outcomes.json").read_text())
            state, first = outcomes["tests"]
            state = {**state, "outcome": health, "diagnostics": DOWN if health != "passed" else None}
            tests = [{**first, "id": case, "title": f"{case}: a title", **(change or {}).get(case, {})} for case in cases]
            write_json(folder / "outcomes.json", {**outcomes, "tests": [state, *tests]})
            write_json(folder / "cases.json", [{"id": case, "status": "automated", "fingerprint": "12345678"} for case in cases])
        return folder

    def fail(self, number=RUN, **options):
        self.github.add(number, self.evidence(number, **options), head_sha=self.commit)
        self.watcher.poll()
        return self.messages()

    def messages(self):
        """New messages since the last call."""
        paths = [path for path in (self.root / "agent-runs" / "inbox").glob("*.json") if not path.name.endswith(".answer.json")]
        new = [path for path in sorted(paths, key=lambda path: path.stat().st_mtime_ns) if path not in getattr(self, "read", [])]
        self.read = paths
        for path in new:
            Inbox(path.parent).load(path)
        return [json.loads(path.read_text(encoding="utf-8")) for path in new]

    def answer(self, message, answer="investigate", **changes):
        content = {"id": message["id"], "answer": answer, "time": "2026-01-01T12:00:00Z", **changes}
        write_json(self.root / "agent-runs" / "inbox" / f"{message['id']}.answer.json", content)
        self.watcher.poll()
        return self.messages()

    def finding(self, name="F-001", branch="main", case="TC-001", also=(), folder="findings", **options):
        target = self.root / folder / name
        shutil.copytree(self.evidence(f"of-{name}", **options), target / "evidence")
        write_json(target / "finding.json", {"id": name, "case": case, "affectedVersion": "v1", "causes": [cause()],
                                            **({"alsoCases": [{"case": other} for other in also]} if also else {})})  # fmt: skip
        if branch:
            self.push(branch)

    # The rows of FR-024

    def test_missing_or_unreadable_evidence_is_an_alert(self):
        self.github.add(201)
        self.github.add(202, self.evidence(202), head_sha=self.commit)
        self.github.expired.add(202)
        self.github.add(203, self.evidence(203, outcomes=False), head_sha=self.commit)
        self.github.add(204, head_sha=self.commit)
        self.github.files[204] = b"no archive"
        # From another commit than GitHub names, and from another run.
        self.github.add(205, self.evidence(205), head_sha="b" * 40)
        self.github.add(206, self.evidence(207), head_sha=self.commit)
        self.github.add(208, self.evidence(208, change={"TC-001": {"errors": None}}), head_sha=self.commit)
        self.github.add(209, self.evidence(209, cases=("../x",)), head_sha=self.commit)
        self.watcher.poll()
        messages = self.messages()
        self.assertEqual([(message["kind"], message["run"]) for message in messages], [("alert", number) for number in (201, 202, 203, 204, 205, 206, 208, 209)])
        self.assertEqual(self.started, [])

    def test_a_secret_in_the_evidence_is_an_alert_and_leaves_no_copy(self):
        messages = self.fail(log=f"value {SECRET}\n")
        self.assertEqual([message["kind"] for message in messages], ["alert"])
        self.assertNotIn(SECRET, messages[0]["text"])
        self.assertEqual((self.started, list((self.root / "agent-runs").glob("2*"))), ([], []))

    def test_an_unhealthy_application_is_an_alert_with_its_state(self):
        for number, options in ((201, {"cases": ("TC-001", "TC-002"), "change": {"TC-002": {"diagnostics": DOWN}}}), (202, {"health": "failed"})):
            message, = self.fail(number, **options)
            self.assertEqual(message["kind"], "alert")
            for text in ("not healthy", "TC-001", "500"):
                self.assertIn(text, message["text"])
        self.assertEqual(self.started, [])

    def test_a_failed_run_without_a_failed_test_is_an_alert(self):
        message, = self.fail(outcome="passed")
        self.assertEqual(message["kind"], "alert")
        self.assertIn("no test failed", message["text"].lower())

    def test_known_failures_name_their_findings(self):
        self.finding("F-001", also=["TC-002"], cases=("TC-001", "TC-002"))
        # Not collected yet, so only on its bot branch.
        self.finding("F-002", "bot/finding-f-002", case="TC-003", cases=("TC-003",))
        self.git("reset", "-q", "--hard", "refs/remotes/origin/main")
        message, = self.fail(cases=("TC-001", "TC-002", "TC-003"))
        self.assertEqual(message["kind"], "known")
        for text in ("TC-001: known, F-001", "TC-002: known, F-001", "TC-003: known, F-002"):
            self.assertIn(text, message["text"])
        self.assertEqual(self.started, [])

    def test_another_error_version_or_case_is_new(self):
        self.finding()
        self.answers = [proposal(cause("environment")), review()] * 4
        for number, options in ((201, {"change": {"TC-001": {"errors": [ERROR + "."]}}}), (202, {"version": "v2"}), (203, {"cases": ("TC-002",)}),
                                (204, {"change": {"TC-001": {"errors": []}}})):  # fmt: skip
            with self.subTest(number):
                shutil.rmtree(self.root / "agent-runs", ignore_errors=True)
                self.watcher = self.new_watcher()
                self.watcher.poll()
                # Another version has no known finding to compare with.
                if number != 202:
                    self.answers.insert(0, {"finding": None, "quote": "", "reason": "Different"})
                self.assertEqual([message["kind"] for message in self.fail(number, **options)], ["analysis"])

    def test_one_new_failure_starts_the_agent_and_shows_the_known_ones(self):
        self.finding()
        self.answers = [{"finding": None, "quote": "", "reason": "Different"}, proposal(), review()]
        message, = self.fail(cases=("TC-001", "TC-002"))
        self.assertEqual((message["kind"], message["run"], message["finding"]), ("analysis", RUN, "F-002"))
        for text in ("TC-002", "Product defect, probable", "The wrong sender is shown", "TC-001: known, F-001", "vulnerability", "Next check: Run it on the fixed version"):
            self.assertIn(text, message["text"])
        self.assertEqual(self.started, [["--cases", "TC-002", "--finding", "F-002"]])
        draft, = (self.root / "agent-runs").glob("*/output/F-002/draft")
        self.assertEqual(message["fingerprint"], watch.fingerprint(draft))
        self.assertTrue((draft / "finding.md").is_file() and (draft / "bug.md").is_file() and (draft / "evidence" / "logs" / "app.log").is_file())
        self.assertEqual(sorted(path.name for path in (draft / "evidence").iterdir()), ["cases.json", "logs", "outcomes.json", "run.json", "spec.md", "test-cases.md"])
        # FR-027: only on this computer.
        self.assertFalse((self.root / "findings" / "F-002").exists())

    def test_three_failures_start_and_four_ask_first(self):
        three, four = ("TC-001", "TC-002"), ("TC-001", "TC-002", "TC-003", "TC-004")
        self.answers = [{"groups": [list(three)]}, proposal(), review(), {"finding": "F-001", "quote": "Error: wrong sender", "reason": "Same"}]
        message, = self.fail(201, cases=three)
        self.assertEqual(message["finding"], "F-001")
        self.assertIn('TC-002: same cause, F-001, "Error: wrong sender"', message["text"])
        question, = self.fail(202, cases=four, version="v2")
        self.assertEqual((question["kind"], len(self.started)), ("question", 1))
        for text in (*four, "draws additional cost"):
            self.assertIn(text, question["text"])

    # Answers

    def ask(self):
        question, = self.fail(cases=[f"TC-00{number}" for number in range(1, 5)])
        # The sample has only two approved cases, so the real files are not needed here.
        self.replace(start, "add_spec", lambda evidence, case, target=None: None)
        self.answers = [{"groups": []}, Cancelled("The time limit is reached")]
        return question

    def test_the_configuration_says_how_many_failures_start_without_a_question(self):
        self.configure(failures_without_question=1)
        self.assertEqual([message["kind"] for message in self.fail(201, cases=("TC-001", "TC-002"))], ["question"])
        self.answers = [proposal(), review()]
        self.assertEqual([message["kind"] for message in self.fail(202)], ["analysis"])

    def test_with_a_wrong_configuration_the_owner_can_start_later(self):
        self.configure(rounds=0)
        question, = self.fail()
        self.assertEqual((question["kind"], self.started, list((self.root / "agent-runs").glob("2*"))), ("question", [], []))
        for text in ("rounds must be a whole number", "TC-001"):
            self.assertIn(text, question["text"])
        # Still wrong: asked again, and still nothing is lost.
        question, = self.answer(question)
        self.assertEqual((question["kind"], self.started), ("question", []))
        self.configure()
        self.answers = [proposal(), review()]
        message, = self.answer(question)
        self.assertEqual((message["kind"], len(self.started)), ("analysis", 1))

    def test_a_missing_key_is_treated_like_a_wrong_configuration(self):
        message = self.analysis()
        self.configure(provider="openai", model="gpt-6.2-sol")
        self.assertIn("OPENAI_API_KEY", self.change(message)[0]["text"].splitlines()[0])
        self.assertEqual(Inbox(self.root / "agent-runs" / "inbox").changes("F-001"), 0)
        question, = self.fail(201, version="v2")
        self.assertEqual((question["kind"], len(self.started)), ("question", 1))
        self.assertIn("OPENAI_API_KEY", question["text"])
        self.replace(watch, "keys", lambda: ("1", "x"))
        self.assertEqual(watch.main([]), 2)

    def test_known_failures_need_no_configuration(self):
        self.finding()
        self.configure(rounds=0)
        self.assertEqual([message["kind"] for message in self.fail()], ["known"])

    def test_does_not_start_with_a_wrong_configuration(self):
        self.configure(rounds=0)
        self.replace(watch, "keys", lambda: ("1", "x"))
        self.assertEqual(watch.main([]), 2)

    def test_only_the_answer_to_an_open_question_starts_the_agent(self):
        question = self.ask()
        self.assertEqual(self.answer(question, "continue"), [])
        self.assertEqual(self.answer(question, id="other"), [])
        (self.root / "agent-runs" / "inbox" / f"{question['id']}.answer.json").write_text("{")
        self.watcher.poll()
        self.assertEqual(self.answer({"id": "200-invented"}), [])
        self.assertEqual(self.started, [])
        self.answer(question)
        self.assertEqual(self.started, [["--cases", "TC-001", "TC-002", "TC-003", "TC-004", "--finding", "F-001"]])
        self.watcher.poll()
        self.assertEqual(len(self.started), 1)
        record, = (self.root / "agent-runs").glob("2*/output/run.jsonl")
        self.assertEqual([json.loads(line)["result"] for line in record.read_text().splitlines()][0], "investigate")

    def test_an_agreement_survives_an_outage_of_github(self):
        question = self.ask()
        self.github.error = watch.Unavailable("GitHub did not answer")
        self.assertEqual(self.answer(question), [])
        self.github.error = None
        self.new_watcher().poll()
        self.assertEqual(len(self.started), 1)

    def test_a_limit_keeps_the_draft_and_asks_for_the_rest(self):
        self.configure(usd_per_run=0.75)
        self.answers = [{"groups": []}, proposal(cause("environment")), review()]
        analysis, question = self.fail(cases=("TC-001", "TC-002"))
        self.assertEqual((analysis["kind"], analysis["finding"], question["kind"]), ("analysis", "F-001", "remaining"))
        self.assertIn("TC-002: not analysed", analysis["text"])
        self.assertIn("limit", question["text"])
        self.configure()
        self.answers = [{"finding": None, "quote": "", "reason": "Different"}, proposal(cause("environment")), review()]
        second, = self.answer(question)
        # Only the test that is left, with the next number.
        self.assertEqual((second["finding"], self.started[-1]), ("F-002", ["--cases", "TC-002", "--finding", "F-002"]))
        self.assertIn("TC-001: known, F-001", second["text"])

    def test_a_container_that_does_not_start_leads_to_a_question(self):
        for number, error in enumerate((OSError("no docker"), subprocess.TimeoutExpired("docker", 1), subprocess.CalledProcessError(1, "docker")), 201):
            with unittest.mock.patch.object(start, "run_container", side_effect=error):
                question, = self.fail(number)
            self.assertEqual(question["kind"], "question")
            self.assertIn("TC-001", question["text"])

    def test_a_draft_that_fails_the_check_is_not_offered(self):
        self.answers = [proposal(cause("environment")), review()]
        with unittest.mock.patch.object(start, "check_finding", return_value=False):
            question, = self.fail()
        self.assertEqual(question["kind"], "question")
        self.assertIn("finding check", question["text"])
        # Its number stays used, and it explains nothing.
        self.answers = [proposal(cause("environment")), review()]
        self.assertEqual(self.fail(201)[0]["finding"], "F-002")

    def test_a_failure_with_the_cause_of_an_old_finding_only_is_known(self):
        self.finding()
        self.answers = [{"finding": "F-001", "quote": "Error: wrong sender", "reason": "Same"}]
        message, = self.fail(cases=("TC-002",))
        self.assertEqual(message["kind"], "known")
        self.assertIn("TC-002: same cause, F-001", message["text"])

    # Investigate in a request to close a bug

    def retest(self, run=RUN, cases=("TC-002",), **changes):
        id = changes.pop("id", f"retest-{run}")
        content = {"id": id, "answer": "investigate", "run": run, "cases": list(cases), "time": "2026-01-01T12:00:00Z", **changes}
        write_json(self.root / "agent-runs" / "inbox" / f"{id}.answer.json", content)
        self.watcher.poll()
        return self.messages()

    def old_run(self, **options):
        """A failed retest that ended before the watcher started."""
        self.github.add(OLD, self.evidence(OLD, **options), head_sha=self.commit)

    def test_investigate_starts_the_agent_only_for_the_named_tests_and_once(self):
        cases = ("TC-001", "TC-002", "TC-003", "TC-004")
        self.old_run(cases=cases)
        self.answers = [proposal(cause("environment")), review()]
        message, = self.retest(OLD)
        self.assertEqual((message["kind"], message["run"], self.started), ("analysis", OLD, [["--cases", "TC-002", "--finding", "F-001"]]))
        record, = (self.root / "agent-runs").glob("2*/output/run.jsonl")
        self.assertEqual(json.loads(record.read_text().splitlines()[0])["message"], f"retest-{OLD}")
        self.watcher.poll()
        self.new_watcher().poll()
        self.assertEqual((self.messages(), len(self.started)), ([], 1))

    def test_a_wrong_configuration_keeps_the_named_tests(self):
        self.configure(rounds=0)
        self.old_run(cases=("TC-001", "TC-002"))
        question, = self.retest(OLD)
        self.assertEqual((question["kind"], self.started), ("question", []))
        self.configure()
        self.answers = [proposal(), review()]
        self.answer(question)
        self.assertEqual(self.started[0][:3], ["--cases", "TC-002", "--finding"])

    def test_investigate_names_the_finding_of_a_failure_that_was_analysed_already(self):
        self.finding(case="TC-002", cases=("TC-002",))
        self.old_run(cases=("TC-001", "TC-002"))
        message, = self.retest(OLD)
        self.assertEqual((message["kind"], self.started), ("notice", []))
        self.assertIn("TC-002: known, F-001", message["text"])

    def test_investigate_after_an_automatic_analysis_names_its_draft(self):
        self.analysis()
        message, = self.retest(cases=("TC-001",))
        self.assertEqual((message["kind"], len(self.started)), ("notice", 1))
        self.assertIn("TC-001: known, F-001", message["text"])

    def test_investigate_accepts_only_a_manual_run_of_main(self):
        for number, change in enumerate(({"event": "push"}, {"head_branch": "other"}, {"path": "other.yml"}), 301):
            self.github.add(number, **change)
            message, = self.retest(number)
            self.assertEqual(message["kind"], "notice")
            self.assertIn("No analysis was started", message["text"])
        self.assertEqual(self.started, [])

    def test_a_broken_request_to_investigate_is_ignored(self):
        self.old_run(cases=("TC-001", "TC-002"))
        for change in ({"cases": []}, {"cases": ["../x"]}, {"cases": [1]}, {"cases": "TC-002"}, {"run": "100"}, {"run": True}, {"run": 999}, {"answer": "continue"}):
            with self.subTest(change):
                content = {"id": f"retest-{OLD}", "answer": "investigate", "run": OLD, "cases": ["TC-002"], **change}
                write_json(self.root / "agent-runs" / "inbox" / f"retest-{OLD}.answer.json", content)
                self.watcher.poll()
        self.assertEqual((self.messages(), self.started), ([], []))

    def test_investigate_survives_an_outage_of_github(self):
        self.old_run(cases=("TC-002",))
        self.answers = [proposal(cause("environment")), review()]
        for error in (watch.Unavailable("GitHub did not answer"), watch.NotAllowed("HTTP 422")):
            self.github.error = error
            self.assertEqual(self.retest(OLD), [])
        self.github.error = None
        self.new_watcher().poll()
        self.assertEqual(len(self.started), 1)

    # /stats

    def ask_stats(self, finding="", id="stats-0123456789ab", **changes):
        inbox = self.root / "agent-runs" / "inbox"
        write_json(inbox / f"{id}.answer.json", {"id": id, "answer": "stats", "finding": finding, "time": "2026-01-01T12:00:00Z", **changes})
        watch.answer_stats(inbox)
        return self.messages()

    def test_stats_answers_each_question_once(self):
        self.analysis()
        for number, finding in enumerate(("", "F-001")):
            message, = self.ask_stats(finding, f"stats-00000000000{number}")
            self.assertEqual((message["kind"], message["run"]), ("stats", 0))
            self.assertIn("Leading cause: product defect, probable", message["text"])
        watch.answer_stats(self.root / "agent-runs" / "inbox")
        self.assertEqual(self.messages(), [])

    def test_stats_says_when_nothing_is_stored(self):
        self.assertIn("No analysis is stored", self.ask_stats()[0]["text"])
        self.assertIn("No analysis of F-009 is stored", self.ask_stats("F-009", "stats-000000000009")[0]["text"])

    def test_stats_that_cannot_be_read_do_not_stop_the_watcher(self):
        with unittest.mock.patch.object(watch.stats, "report", side_effect=KeyError("round")):
            message, = self.ask_stats()
        self.assertIn("cannot be read", message["text"])

    def test_a_broken_question_for_stats_is_ignored(self):
        for change in ({"finding": "../x"}, {"finding": None}, {"answer": "continue"}, {"id": "stats-other"}):
            with self.subTest(change):
                self.assertEqual(self.ask_stats(**change) if "id" not in change else self.ask_other_id(), [])
        inbox = self.root / "agent-runs" / "inbox"
        for text in ("{", "[]"):
            (inbox / "stats-0123456789ab.answer.json").write_text(text)
            watch.answer_stats(inbox)
        self.assertEqual(self.messages(), [])

    def ask_other_id(self):
        inbox = self.root / "agent-runs" / "inbox"
        write_json(inbox / "stats-0123456789ab.answer.json", {"id": "stats-ba9876543210", "answer": "stats", "finding": ""})
        watch.answer_stats(inbox)
        return self.messages()

    def test_shows_that_it_runs_and_that_it_ended(self):
        stop, file = threading.Event(), self.root / "agent-runs" / "inbox" / "watcher.alive"
        thread = threading.Thread(target=watch.show_alive, args=(file, stop))
        thread.start()
        for _ in range(500):
            if file.exists():
                break
            thread.join(0.01)
        self.assertTrue(Inbox(file.parent).watched())
        stop.set()
        thread.join(5)
        self.assertFalse(file.exists())

    def test_a_question_does_not_wait_for_the_watcher_and_ends_with_it(self):
        from knowledge import ask

        stop, inbox = threading.Event(), self.root / "agent-runs" / "inbox"
        calls, second = [], threading.Event()

        def answer_slack(folder):
            calls.append(folder)
            if len(calls) == 1:
                raise PermissionError("locked")
            second.set()

        self.replace(watch, "SECONDS_BETWEEN_SIGNS", 0.01)
        self.replace(ask, "answer_slack", answer_slack)
        self.replace(watch.sys, "stderr", io.StringIO())
        thread = threading.Thread(target=watch.answer_questions, args=(inbox, stop))
        thread.start()
        self.assertTrue(second.wait(5))
        stop.set()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(calls[0], inbox)

    # Answers to an analysis

    def analysis(self, *answers):
        self.answers = list(answers) or [proposal(), review()]
        message, = self.fail()
        self.draft, = (self.root / "agent-runs").glob("*/output/F-001/draft")
        return message

    def go_on(self, message, answer="continue", **changes):
        return self.answer(message, answer, **{"fingerprint": message["fingerprint"], **changes})

    def test_continue_publishes_the_draft_and_asks_by_its_leading_cause(self):
        defect, unknown, other = cause(), cause("unknown", "Too little evidence"), cause("environment")
        cases = [([proposal(defect), review()], "file"), ([proposal(unknown)], "task"), ([proposal(unknown, defect)], "task"),
                 ([proposal(other), review()], None), ([proposal(other, defect), review()], "file")]  # fmt: skip
        for answers, action in cases:
            with self.subTest(action):
                shutil.rmtree(self.root / "agent-runs")
                shutil.rmtree(self.root / "downloads", ignore_errors=True)
                self.drafts.published.clear()
                self.watcher = self.new_watcher()
                self.github.runs.pop(RUN, None)
                self.watcher.poll()
                notice, = self.go_on(self.analysis(*answers))
                self.assertEqual(self.drafts.published, [("F-001", action)])
                self.assertEqual((notice["kind"], notice["finding"]), ("notice", "F-001"))
                self.assertIn("bot/finding-f-001", notice["text"])
                self.assertIn({"file": "file its bug", "task": "create its task", None: "Nothing more is requested"}[action], notice["text"])

    def test_each_analysis_is_answered_once_and_the_answer_is_recorded(self):
        message = self.analysis()
        self.go_on(message)
        self.watcher.poll()
        self.new_watcher().poll()
        self.assertEqual((len(self.drafts.published), self.messages()), (1, []))
        record = [json.loads(line) for line in (self.draft.parent.parent / "run.jsonl").read_text(encoding="utf-8").splitlines()]
        answers = [(line["result"], line["finding"], line["message"], line["done"]) for line in record if line["step"] == "answer"]
        self.assertEqual(answers, [("continue", "F-001", message["id"], True)])

    def test_keep_private_publishes_nothing(self):
        notice, = self.go_on(self.analysis(), "keep-private")
        self.assertEqual((notice["kind"], self.drafts.published), ("notice", []))
        self.assertIn("output/F-001/draft", notice["text"])
        self.assertTrue(self.draft.is_dir())

    def test_an_answer_with_another_fingerprint_or_name_changes_nothing(self):
        message = self.analysis()
        for answer, changes in (("continue", {"fingerprint": "0" * 64}), ("investigate", {}), ("continue", {"id": "x"})):
            self.assertEqual(self.go_on(message, answer, **changes), [])
        self.assertEqual((self.drafts.published, len(self.started)), ([], 1))

    def test_a_changed_draft_is_shown_again_before_it_is_published(self):
        message = self.analysis()
        path = self.draft / "bug.md"
        path.write_text(path.read_text(encoding="utf-8") + "\nOne more line\n", encoding="utf-8")
        again, = self.go_on(message)
        self.assertEqual((self.drafts.published, again["kind"], again["finding"]), ([], "analysis", "F-001"))
        self.assertIn("changed", again["text"].splitlines()[0])
        self.assertNotEqual((again["id"], again["fingerprint"]), (message["id"], message["fingerprint"]))
        self.go_on(again)
        self.assertEqual(self.drafts.published, [("F-001", "file")])

    def test_a_draft_that_is_broken_or_gone_is_not_offered_again(self):
        message = self.analysis()
        (self.draft / "bug.md").unlink()
        notice, = self.go_on(message)
        self.assertEqual((notice["kind"], self.drafts.published), ("notice", []))
        self.assertIn("finding check", notice["text"])
        self.answers = [proposal(cause("environment")), review()]
        self.github.add(201, self.evidence(201, version="v2"), head_sha=self.commit)
        self.watcher.poll()
        second, = self.messages()
        shutil.rmtree(next((self.root / "agent-runs").glob("*/output/F-002")))
        self.assertEqual([message["kind"] for message in self.go_on(second)], ["notice"])

    def test_a_secret_in_the_draft_stops_the_publishing(self):
        message = self.analysis()
        (self.draft / "bug.md").write_text(f"# Title\n\nThe probable cause: {SECRET}\n")
        again, = self.go_on(message)
        self.assertEqual((again["kind"], self.drafts.published), ("notice", []))
        self.assertNotIn(SECRET, again["text"])

    def test_after_a_failed_publishing_the_owner_can_press_again(self):
        message = self.analysis()
        for error in (watch.Unavailable("GitHub did not answer"), watch.NotAllowed("GitHub refused the request with HTTP 403"), ZeroDivisionError("x")):
            self.drafts.error = error
            again, = self.go_on(message)
            self.assertEqual((again["kind"], again["fingerprint"]), ("analysis", message["fingerprint"]))
            self.assertIn("Publishing failed", again["text"].splitlines()[0])
            self.assertNotEqual(again["id"], message["id"])
            message = again
        self.drafts.error = None
        self.assertEqual([notice["kind"] for notice in self.go_on(message)], ["notice"])
        self.assertEqual(len(self.drafts.published), 1)

    def test_a_stop_while_publishing_is_made_up_for_after_the_start(self):
        message = self.analysis()
        self.drafts.error = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.go_on(message)
        self.drafts.error = None
        self.new_watcher().poll()
        self.assertEqual(self.drafts.published, [("F-001", "file")])

    # Request changes (FR-038 to FR-041 of spec 004)

    def change(self, message, name="analyse-again", note="Look at the mail server", **changes):
        return self.go_on(message, name, finding="F-001", note=note, **changes)

    def drafts_of(self, finding="F-001"):
        return [self.draft, *(path for path in (self.root / "agent-runs").glob(f"*/output/{finding}/draft") if path != self.draft)]

    def new_text(self, old, new):
        title, _, text = (self.draft / "bug.md").read_text(encoding="utf-8").partition("\n\n")
        assert old in text
        return {"title": title.removeprefix("# "), "text": text.replace(old, new)}

    def test_analyse_again_gives_a_checked_new_version(self):
        message = self.analysis()
        before = watch.fingerprint(self.draft)
        self.answers = [proposal(cause("environment", "The mail server was slow")), review()]
        again, = self.change(message)
        self.assertEqual((again["kind"], again["finding"], again["run"]), ("analysis", "F-001", RUN))
        for text in ("Look at the mail server", "Analyse again", "Product defect, probable", "Environment, probable", "The mail server was slow"):
            self.assertIn(text, again["text"])
        self.assertIn("Look at the mail server", self.model.requests[0])
        old, new = self.drafts_of()
        self.assertEqual((watch.fingerprint(old), watch.fingerprint(new)), (before, again["fingerprint"]))
        # FR-041: the note stays in the record and out of the draft.
        self.assertFalse([path for path in new.rglob("*") if path.is_file() and b"Look at the mail" in path.read_bytes()])
        self.assertIn("Look at the mail", (old.parent.parent / "run.jsonl").read_text(encoding="utf-8"))
        # It needs Continue again, and publishing knows the earlier version.
        self.assertEqual(self.drafts.published, [])
        self.go_on(again)
        self.assertEqual((self.drafts.published, self.drafts.earlier), ([("F-001", None)], [old]))
        # Both were made in the same second here, so only one of them can be asked for.
        shutil.rmtree(old.parents[2])
        self.assertIn("F-001 (TC-001)", watch.stats.report(self.root / "agent-runs", "F-001"))

    def test_change_the_text_changes_nothing_else(self):
        message = self.analysis()
        self.answers = [self.new_text("Cause (probable)", "Cause (confirmed)"), self.new_text("Send the transcript", "Send the transcript of a solved conversation")]
        again, = self.change(message, "change-text", "Say which conversation")
        old, new = self.drafts_of()
        different = [path.relative_to(new).as_posix() for path in new.rglob("*") if path.is_file() and path.read_bytes() != (old / path.relative_to(new)).read_bytes()]
        self.assertEqual(different, ["bug.md"])
        self.assertEqual(self.answers, [])
        for text in ("Say which conversation", "of a solved conversation", "Causes, quotes and confidence are the same"):
            self.assertIn(text, again["text"])
        shutil.rmtree(old.parents[2])
        self.assertIn("New text only", watch.stats.report(self.root / "agent-runs", "F-001"))

    def test_analyse_again_says_that_it_replaces_the_text(self):
        message = self.analysis()
        self.answers = [{**self.new_text("Send the transcript", "Send it"), "title": "My title"}]
        message, = self.change(message, "change-text")
        self.answers = [proposal(), review()]
        again, = self.change(message)
        self.assertIn("was My title, now Not true in Chatwoot v1", again["text"])
        self.assertIn("written new from the analysis", again["text"])

    def test_without_a_new_version_the_earlier_one_is_offered_again(self):
        message = self.analysis()
        for number, (name, answers) in enumerate((("analyse-again", [Cancelled("The cost limit is reached")]), ("change-text", [self.new_text("(probable)", "(confirmed)")] * 3))):
            with self.subTest(name):
                self.answers = answers
                again, = self.change(message, name)
                self.assertEqual((again["kind"], again["fingerprint"]), ("analysis", message["fingerprint"]))
                self.assertIn(("cost limit", "3 rounds")[number], again["text"].splitlines()[0])
                message = again
        self.go_on(message)
        self.assertEqual(self.drafts.published, [("F-001", "file")])

    def test_a_finding_without_a_text_can_only_be_analysed_again(self):
        again, = self.change(self.analysis(proposal(cause("environment")), review()), "change-text")
        self.assertIn("no text of a bug or task", again["text"].splitlines()[0])
        self.assertEqual((len(self.started), again["kind"]), (1, "analysis"))

    def test_a_fourth_version_is_never_made(self):
        message = self.analysis()
        for _ in range(3):
            self.answers = [proposal(), review()]
            message, = self.change(message)
        again, = self.change(message)
        self.assertIn("at most 3 new versions", again["text"].splitlines()[0])
        self.assertEqual((len(self.started), again["fingerprint"]), (4, message["fingerprint"]))

    def test_a_wrong_configuration_uses_up_no_new_version(self):
        message = self.analysis()
        self.configure(rounds=0)
        for _ in range(4):
            first, message = message, self.change(message)[0]
            self.assertIn("rounds must be a whole number", message["text"].splitlines()[0])
            self.assertEqual((len(self.started), message["fingerprint"]), (1, first["fingerprint"]))
            # The bot counts too.
            self.assertEqual(Inbox(self.root / "agent-runs" / "inbox").changes("F-001"), 0)
        self.configure(new_versions=1)
        self.answers = [proposal(), review()]
        message, = self.change(message)
        self.assertIn("request 1 of at most 1", message["text"])
        again, = self.change(message)
        self.assertIn("at most 1 new version.", again["text"].splitlines()[0])

    def test_a_stop_during_a_new_version_never_starts_it_again(self):
        message = self.analysis()
        self.answers = [KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            self.change(message)
        self.watcher = self.new_watcher()
        self.watcher.poll()
        again, = self.messages()
        self.assertIn("stopped", again["text"].splitlines()[0])
        self.assertEqual((again["fingerprint"], len(self.started)), (message["fingerprint"], 2))
        self.watcher.poll()
        self.assertEqual(self.messages(), [])

    def test_other_tests_with_the_same_cause_stay_only_with_that_cause(self):
        for route, kept in (("product-defect", ["TC-002"]), ("environment", [])):
            with self.subTest(route):
                shutil.rmtree(self.root / "agent-runs")
                shutil.rmtree(self.root / "downloads", ignore_errors=True)
                self.watcher = self.new_watcher()
                self.github.runs.pop(RUN, None)
                self.watcher.poll()
                self.answers = [{"groups": [["TC-001", "TC-002"]]}, proposal(), review(), {"finding": "F-001", "quote": "Error: wrong sender", "reason": "Same"}]
                message, = self.fail(cases=("TC-001", "TC-002"))
                self.draft, = (self.root / "agent-runs").glob("*/output/F-001/draft")
                self.answers = [proposal(cause(route)), review()]
                again, = self.change(message)
                new = json.loads((self.drafts_of()[-1] / "finding.json").read_text(encoding="utf-8"))
                self.assertEqual([also["case"] for also in new["alsoCases"]], kept)
                self.assertIn("not checked again: TC-002" if kept else "no longer part of it: TC-002", again["text"])

    def request_changes(self, number=900, id="change-0123456789ab", fingerprint="e" * 64, **changes):
        content = {"id": id, "answer": "analyse-again", "finding": "F-001", "note": "Look again", "fingerprint": fingerprint, "run": number, "time": "2026-01-01T12:00:00Z", **changes}
        write_json(self.root / "agent-runs" / "inbox" / f"{id}.answer.json", content)
        self.watcher.poll()
        return self.messages()

    def test_a_rejected_request_leads_to_a_new_version_once(self):
        self.go_on(self.analysis())
        self.requests.add(900, "e" * 64)
        self.answers = [proposal(), review()]
        again, = self.request_changes()
        self.assertEqual((again["kind"], again["finding"]), ("analysis", "F-001"))
        self.watcher.poll()
        self.new_watcher().poll()
        self.assertEqual((self.messages(), len(self.started)), ([], 2))
        self.go_on(again)
        self.assertEqual((self.drafts.published, self.drafts.earlier), ([("F-001", "file")] * 2, [self.draft]))

    def test_a_request_that_was_not_rejected_changes_nothing(self):
        self.go_on(self.analysis())
        cases = ({"state": "approved"}, {"state": None}, {"fingerprint": "d" * 64}, {"login": "someone"}, {"finding": "F-002"}, {"path": ".github/workflows/x.yml"})
        for number, change in enumerate(cases, 901):
            with self.subTest(change):
                self.requests.add(number, **{"fingerprint": "e" * 64, **change})
                notice, = self.request_changes(number, f"change-{number:012}")
                self.assertEqual(notice["kind"], "notice")
                self.assertIn("No new version", notice["text"])
        self.assertEqual(len(self.started), 1)

    def test_a_rejection_that_github_does_not_show_yet_is_read_again(self):
        self.go_on(self.analysis())
        self.requests.add(900, "e" * 64, state=None, status="in_progress")
        self.assertEqual(self.request_changes(), [])
        self.requests.add(900, "e" * 64)
        self.answers = [proposal(), review()]
        self.watcher.poll()
        self.assertEqual([message["kind"] for message in self.messages()], ["analysis"])

    def test_a_request_of_an_unknown_draft_says_so(self):
        self.requests.add(900, "e" * 64, finding="F-009")
        notice, = self.request_changes(finding="F-009")
        self.assertEqual((notice["kind"], notice["run"], self.started), ("notice", 0, []))
        self.assertIn("F-009", notice["text"])

    def test_a_broken_change_is_ignored(self):
        self.go_on(self.analysis())
        self.requests.add(900, "e" * 64)
        for change in ({"note": ""}, {"note": "x" * 2001}, {"note": None}, {"finding": "../x"}, {"answer": "continue"}, {"run": "900"}, {"fingerprint": None}):
            with self.subTest(change):
                self.assertEqual(self.request_changes(**change), [])
        self.assertEqual(len(self.started), 1)

    # Which runs

    def test_ignores_every_other_run(self):
        folder = self.evidence()
        for number, change in enumerate(({"conclusion": "success"}, {"conclusion": "cancelled"}, {"event": "pull_request"}, {"head_branch": "x"},
                                         {"path": ".github/workflows/rerun.yml"}, {"head_repository": {"full_name": "someone/fork"}}, {"head_repository": None},
                                         {"status": "in_progress", "conclusion": None}), 201):  # fmt: skip
            self.github.add(number, folder, head_sha=self.commit, **change)
        self.watcher.poll()
        self.assertEqual((self.messages(), self.started), ([], []))
        # It is handled when it ends.
        self.github.add(208, head_sha=self.commit)
        self.watcher.poll()
        self.assertEqual(len(self.messages()), 1)

    def test_each_run_is_handled_once_also_after_a_restart(self):
        self.answers = [proposal(cause("environment")), review()]
        self.assertEqual(len(self.fail()), 1)
        self.watcher.poll()
        self.new_watcher().poll()
        self.assertEqual((self.messages(), len(self.started)), ([], 1))

    def test_a_run_that_ended_while_the_watcher_was_off_is_handled_later(self):
        self.github.add(RUN)
        self.new_watcher().poll()
        self.assertEqual([message["run"] for message in self.messages()], [RUN])

    def test_a_stop_during_the_analysis_never_starts_it_again_without_the_owner(self):
        with unittest.mock.patch.object(start, "run_container", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.fail()
        self.new_watcher().poll()
        message, = self.messages()
        self.assertEqual((message["kind"], message["run"], self.started), ("question", RUN, []))
        self.new_watcher().poll()
        self.assertEqual(self.messages(), [])

    def test_an_outage_is_tried_again(self):
        self.github.add(RUN)
        for error in (watch.Unavailable("no answer"), watch.NotAllowed("HTTP 403")):
            self.github.error = error
            self.watcher.poll()
        self.assertEqual(self.messages(), [])
        self.github.error = None
        self.watcher.poll()
        self.assertEqual(len(self.messages()), 1)

    def test_an_unexpected_error_is_an_alert_and_does_not_stop_the_next_run(self):
        self.github.add(201, self.evidence(201), head_sha=self.commit)
        self.github.add(202)
        with unittest.mock.patch.object(self.watcher, "findings", side_effect=ZeroDivisionError):
            self.watcher.poll()
        self.assertEqual([(message["kind"], message["run"]) for message in self.messages()], [("alert", 201), ("alert", 202)])

    def test_the_next_number_is_free_everywhere(self):
        self.finding("F-002")
        self.finding("F-004", "bot/finding-f-004")
        self.git("reset", "-q", "--hard", "refs/remotes/origin/main")
        self.assertEqual(self.watcher.next_number(self.watcher.findings()), 5)
        (self.root / "findings" / "F-006").mkdir()
        self.assertEqual(self.watcher.next_number(self.watcher.findings()), 7)
        (self.root / "agent-runs" / "x" / "output" / "F-009").mkdir(parents=True)
        self.assertEqual(self.watcher.next_number(self.watcher.findings()), 10)

    def test_the_owner_may_name_one_old_run(self):
        self.github.add(OLD, self.evidence(OLD, outcome="passed"), head_sha=self.commit)
        self.watcher.handle_named(OLD)
        self.assertEqual([message["run"] for message in self.messages()], [OLD])
        with self.assertRaisesRegex(start.Refused, "handled already"):
            self.watcher.handle_named(OLD)
        self.github.add(300, event="pull_request")
        with self.assertRaisesRegex(start.Refused, "started by hand"):
            self.watcher.handle_named(300)

    def test_takes_only_its_two_keys_from_the_settings(self):
        (self.root / ".env").write_text('SLACK_BOT_TOKEN=x\nGITHUB_APP_ID=12\nGITHUB_APP_PRIVATE_KEY="line 1\nline 2\n"\nAPPROVAL_APP_PRIVATE_KEY="y"\n')
        self.assertEqual(watch.keys(), ("12", "line 1\nline 2\n"))
        (self.root / ".env").write_text("GITHUB_APP_ID=\n")
        with self.assertRaises(start.Refused):
            watch.keys()

    def test_its_token_may_only_read_test_runs(self):
        self.assertEqual(watch.TestRuns.rights, {"repositories": ["ai-test-flow-tests"], "permissions": {"actions": "read"}})


if __name__ == "__main__":
    unittest.main()
