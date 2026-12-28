import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import settings
from root_cause import graph, start
from root_cause.evidence import Refused
from root_cause.tests.openai_server import KEY, OpenAIServer, answered
from root_cause.tests.samples import CASE, CASES_TABLE, CONFIG_FILE, DOWN, write_config, write_run, write_spec
from root_cause.tests.test_graph import FakeModel, cause, proposal, review

REPOSITORY = start.ROOT
SECRET = "planted-Value-4711"
RUN_CONTAINER = start.run_container


class Folders(unittest.TestCase):
    """A small copy of the repository, with the real checks and the approved specs."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for folder in ("scripts", "src/core", "findings"):
            (self.root / folder).mkdir(parents=True)
        for file in ("package.json", "scripts/check-evidence.ts", "scripts/check_finding.py", "scripts/traceability.py", "src/core/redact.ts"):
            shutil.copyfile(REPOSITORY / file, self.root / file)
        (self.root / ".env").write_text(f"APP_PASSWORD={SECRET}\n")
        self.commit = self.make_tests()
        self.replace(start, "ROOT", self.root)
        self.replace(settings, "FILE", CONFIG_FILE)

    def replace(self, module, name, value):
        patch = mock.patch.object(module, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def make_tests(self) -> str:
        tests = self.root / "ai-test-flow-tests"
        spec = tests / "specs" / "SPEC-001-privacy"
        spec.mkdir(parents=True)
        write_spec(spec)

        def git(*arguments):
            identity = ["-c", "user.name=test", "-c", "user.email=test@example.test", "-c", "commit.gpgsign=false"]
            return subprocess.run(["git", "-C", tests, *identity, *arguments], check=True, capture_output=True, text=True).stdout.strip()

        git("init", "-q")
        git("add", "specs")
        git("commit", "-q", "-m", "tested")
        commit = git("rev-parse", "HEAD")
        (spec / "test-cases.md").write_text(CASES_TABLE.replace("Read the email", "Changed later"))
        git("commit", "-q", "-a", "-m", "later")
        return commit


class StartTest(Folders):
    """The whole way from evidence to a draft, with a fake model instead of the container."""

    def setUp(self):
        super().setUp()
        self.answers = [proposal(), review()]
        self.containers = 0
        self.replace(start, "run_container", self.container)

    def container(self, evidence, output, arguments):
        self.containers += 1
        graph.main([*arguments, "--evidence", str(evidence), "--output", str(output)], FakeModel(*self.answers))

    def go(self, *more, second=None, finding="F-001", **first):
        number = len(list(self.root.glob("run*")))
        run = write_run(self.root / f"run{number}", **{"commit": self.commit, **first})
        options = ["--case", CASE, "--finding", finding, "--run", str(run), *more]
        if second is not None:
            options += ["--second", str(write_run(self.root / f"run{number}b", **{"commit": self.commit, **second}))]
        return start.main(options)

    def runs(self):
        return list((self.root / "agent-runs").glob("*"))

    def test_a_probable_product_defect(self):
        self.assertEqual(self.go(), 0)
        draft = self.root / "findings" / "F-001"
        finding = json.loads((draft / "finding.json").read_text(encoding="utf-8"))
        self.assertEqual((finding["spec"], finding["affectedVersion"], finding.get("fixedVersion")), ("SPEC-001", "v1", None))
        bug = (draft / "bug.md").read_text(encoding="utf-8")
        for text in ("# Not true in Chatwoot v1: The sender is the support address", "Chatwoot v1", "1. Send the transcript", "2. Read the email",
                     "- The sender is the support address", 'Received: "agent.private@example.test"', "Cause (probable)", "logs/app.log, line 4"):
            self.assertIn(text, bug)
        self.assertNotIn("Do something else", bug)
        self.assertIn("(evidence/logs/app.log#L4)", (draft / "finding.md").read_text(encoding="utf-8"))
        self.assertTrue((draft / "evidence" / "logs" / "app.log").is_file())

    def test_the_draft_passes_the_traceability_check(self):
        (self.root / "ai-test-flow-tests" / "package.json").write_text("{}")
        self.assertEqual(self.go(), 0)
        done = subprocess.run([sys.executable, "scripts/traceability.py"], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_confirmed_product_defect(self):
        self.assertEqual(self.go(second={"outcome": "passed", "version": "v2"}), 0)
        self.assertIn("Cause (confirmed)", (self.root / "findings" / "F-001" / "bug.md").read_text(encoding="utf-8"))

    def test_every_other_result_passes_the_finding_check_without_a_bug_text(self):
        self.answers = [proposal(cause("environment")), review()]
        self.assertEqual(self.go(diagnostics=DOWN, second={"outcome": "passed"}), 0)
        self.answers = [proposal()] * 3
        self.assertEqual(self.go(outcomes=False, finding="F-002"), 0)
        self.assertEqual(list(self.root.glob("findings/*/bug.md")), [])

    def test_refuses_before_the_container(self):
        (self.root / "findings" / "F-009").mkdir()
        self.assertEqual(self.go(finding="F-009"), 2)
        self.assertEqual(self.go(finding="../x"), 2)
        self.assertEqual(self.go(outcome="passed"), 2)
        self.assertEqual(self.go(commit="b" * 40), 2)
        self.assertEqual(self.go(commit="--help"), 2)
        self.assertEqual(self.go(log=f"value {SECRET}\n"), 2)
        self.assertEqual(self.go(second={"outcome": "passed", "log": "password=unknown-value\n"}), 2)
        self.assertEqual((self.containers, self.runs()), (0, []))

    def test_gives_the_agent_a_checked_copy_of_the_configuration(self):
        self.assertEqual(self.go(), 0)
        run, = self.runs()
        self.assertEqual((run / "evidence" / "config.toml").read_bytes(), settings.FILE.read_bytes())
        self.assertFalse((self.root / "findings" / "F-001" / "evidence" / "config.toml").exists())

    def test_a_wrong_configuration_stops_before_the_container(self):
        for text in (None, "rounds = 0", settings.FILE.read_text(encoding="utf-8") + f"# {SECRET}\n"):
            with self.subTest(text and text[-20:]):
                file = self.root / "config.toml"
                file.unlink(missing_ok=True)
                if text:
                    file.write_text(text, encoding="utf-8")
                with mock.patch.object(settings, "FILE", file):
                    self.assertEqual(self.go(), 2)
        self.assertEqual((self.containers, self.runs()), (0, []))

    def test_the_container_ends_a_little_later_than_the_agent(self):
        evidence, output = self.root / "agent-runs" / "x" / "evidence", self.root / "agent-runs" / "x" / "output"
        evidence.mkdir(parents=True)
        write_config(evidence, minutes=2)
        with mock.patch.object(subprocess, "run") as run:
            RUN_CONTAINER(evidence, output, [], analyses=3)
        self.assertEqual([call.kwargs["timeout"] for call in run.call_args_list if "timeout" in call.kwargs], [3 * 240])

    def compose(self, **changes):
        """The files and values that the container would get."""
        folder = self.root / "agent-runs" / "y"
        (folder / "evidence").mkdir(parents=True, exist_ok=True)
        write_config(folder / "evidence", **changes)
        # A key that is set outside .env must not get in either.
        with mock.patch.object(subprocess, "run") as run, mock.patch.dict("os.environ", OPENAI_API_KEY="outside", MODEL_API_KEY="outside"):
            RUN_CONTAINER(folder / "evidence", folder / "output", [])
        command = run.call_args_list[1]
        names = [Path(value).name for name, value in zip(command.args[0], command.args[0][1:], strict=False) if name == "-f"]
        self.assertNotIn(KEY, " ".join(command.args[0]))
        environment = command.kwargs["env"]
        self.assertNotIn("OPENAI_API_KEY", environment)
        sites = Path(environment["SITES"]).read_text().split()
        return names, environment.get("MODEL_API_KEY"), sites

    def test_the_container_gets_only_what_belongs_to_the_chosen_provider(self):
        with (self.root / ".env").open("a") as file:
            file.write(f'OPENAI_API_KEY="{KEY}"\nOPENAI_API_KEY_OLD=other\n')
        self.assertEqual(self.compose(), (["compose.yaml", "compose.claude-code.yaml"], None, ["api.anthropic.com", "claude.ai", "platform.claude.com"]))
        self.assertEqual(self.compose(provider="openai", model="gpt-6.2-sol"), (["compose.yaml", "compose.key.yaml"], KEY, ["api.openai.com"]))

    def test_openai_without_a_key_stops_before_the_container(self):
        write_config(self.root, provider="openai", model="gpt-6.2-sol")
        self.replace(settings, "FILE", self.root / "config.toml")
        for line in ("", "OPENAI_API_KEY=\n", 'OPENAI_API_KEY=""\n', "OPENAI_API_KEY=   \nOTHER=x\n"):
            with self.subTest(line):
                (self.root / ".env").write_text(f"APP_PASSWORD={SECRET}\n{line}")
                self.assertEqual(self.go(), 2)
        self.assertEqual((self.containers, self.runs()), (0, []))
        (self.root / ".env").write_text(f"APP_PASSWORD={SECRET}\nOPENAI_API_KEY={KEY}\n")
        self.assertEqual((self.go(), self.containers), (0, 1))

    def test_a_draft_made_with_openai_passes_every_check(self):
        write_config(self.root, provider="openai", model="gpt-6.2-sol")
        self.replace(settings, "FILE", self.root / "config.toml")
        with (self.root / ".env").open("a") as file:
            file.write(f"OPENAI_API_KEY={KEY}\n")
        server = OpenAIServer(answered(proposal()), answered(review()))
        self.addCleanup(server.close)

        def container(evidence, output, arguments):
            with server.used():
                graph.main([*arguments, "--evidence", str(evidence), "--output", str(output)])

        self.replace(start, "run_container", container)
        self.assertEqual((self.go(), server.problems), (0, []))
        draft = self.root / "findings" / "F-001"
        ai = json.loads((draft / "finding.json").read_text(encoding="utf-8"))["ai"]
        self.assertEqual((ai["provider"], ai["model"], ai["costUsd"], ai["costFrom"]), ("openai", "gpt-6.2-sol", 0.008, "calculated"))
        self.assertTrue((draft / "bug.md").is_file())
        for path in self.root.rglob("*"):
            if path.is_file() and ".git" not in path.parts and path.name != ".env":
                self.assertNotIn(KEY, path.read_text(encoding="utf-8", errors="replace"), path.name)

    def test_planted_keys_of_both_providers_never_leave_the_computer(self):
        with (self.root / ".env").open("a") as file:
            file.write("OPENAI_API_KEY=sk-planted-4711-one\nANTHROPIC_API_KEY=sk-ant-planted-4711-two\n")
        for key in ("sk-planted-4711-one", "sk-ant-planted-4711-two"):
            with self.subTest(key):
                self.assertEqual(self.go(log=f"value {key}\n"), 2)
        self.assertEqual((self.containers, self.runs()), (0, []))

    def test_leaves_the_html_report_behind(self):
        run = write_run(self.root / "source", commit=self.commit)
        (run / "report").mkdir()
        (run / "report" / "index.html").write_text("report")
        start.copy_run(run, self.root / "target")
        self.assertFalse((self.root / "target" / "report").exists())

    def test_a_folder_without_a_run_is_refused(self):
        with self.assertRaises(Refused):
            start.copy_run(self.root / "nothing", self.root / "target")

    def test_a_draft_that_fails_the_check_is_not_added(self):
        with mock.patch.object(start, "check_finding", return_value=False):
            self.assertEqual(self.go(), 1)
        self.assertEqual(list((self.root / "findings").iterdir()), [])

    def test_a_stopped_or_broken_container_leaves_a_record(self):
        for error in (KeyboardInterrupt(), subprocess.TimeoutExpired("docker", 1), OSError("no docker"), None):
            with self.subTest(error), mock.patch.object(start, "run_container", side_effect=error):
                self.assertEqual(self.go(), 1)
        records = [json.loads((run / "output" / "run.jsonl").read_text()) for run in self.runs()]
        self.assertEqual({record["result"] for record in records}, {"cancelled"})
        self.assertEqual(len({record["reason"] for record in records}), 4)

    def test_plain_writes_no_draft(self):
        self.answers = [proposal()]
        self.assertEqual(self.go("--plain"), 0)
        self.assertEqual(list((self.root / "findings").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
