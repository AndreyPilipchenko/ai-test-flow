"""Waits for failed test runs and tells the owner what happened. Starts the root cause agent only where FR-024 allows it.

Runs on the owner's computer. It writes messages to agent-runs/inbox/ and publishes nothing. See agents/README.md.
"""

import argparse
import hashlib
import io
import json
import re
import shutil
import socket
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "agents"), str(ROOT / "approvals")]
from github import GitHub, Unavailable, run_link  # noqa: E402
from github import Refused as NotAllowed  # noqa: E402

from root_cause import readable, start  # noqa: E402
from root_cause.evidence import RUN_FILES, Refused, Run  # noqa: E402

TESTS = "ai-test-flow-tests"
WORKFLOW = "checks.yml"
SECONDS_BETWEEN_POLLS = 60
MAX_BYTES = 100_000_000
# Without a question first.
MOST_FAILURES = 3
HIGHEST_COST = "6 US dollars"
LOCK_PORT = 47653


class TestRuns(GitHub):
    """The agent bot's app, with a token that can only read test runs."""

    rights = {"repositories": [TESTS], "permissions": {"actions": "read"}}


@dataclass
class Finding:
    id: str
    # Case, version and errors of each failure that it describes.
    failures: list[tuple[str, str | None, list[str]]]
    causes: list[dict] = field(default_factory=list)


def git(folder: Path, *arguments: str) -> str:
    try:
        done = subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, encoding="utf-8", timeout=120)
    except subprocess.TimeoutExpired as error:
        raise Unavailable(f"git {arguments[0]} did not end") from error
    if done.returncode:
        raise Unavailable(f"git {arguments[0]} failed: {done.stderr.strip()}")
    return done.stdout


def fetch(folder: Path) -> None:
    git(folder, "fetch", "-q", "origin")


def keys() -> tuple[str, str]:
    """Only the agent bot's two values, so that no Slack key gets in here."""
    text = (start.ROOT / ".env").read_text(encoding="utf-8")
    app = re.search(r"^GITHUB_APP_ID=[\"']?(\d+)", text, re.MULTILINE)
    key = re.search(r'^GITHUB_APP_PRIVATE_KEY="([^"]+)"', text, re.MULTILINE)
    if not app or not key:
        raise Refused("Set GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY in .env")
    return app[1], key[1]


def fingerprint(folder: Path) -> str:
    checksum = hashlib.sha256()
    for path in sorted((path for path in folder.rglob("*") if path.is_file()), key=lambda path: path.relative_to(folder).as_posix()):
        checksum.update(f"{path.relative_to(folder).as_posix()}\n{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return checksum.hexdigest()


def write_whole(path: Path, value) -> None:
    """Nobody ever reads half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_name(path.name + ".tmp")
    unfinished.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    unfinished.replace(path)


def unpack(archive: bytes, folder: Path) -> None:
    """Takes only the files that are evidence, by name, so that no path can lead out of the folder."""
    (folder / "logs").mkdir(parents=True)
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as file:
            wanted = [entry for entry in file.infolist() if entry.filename in RUN_FILES or re.fullmatch(r"logs/\w[\w.-]*\.log", entry.filename)]
            if sum(entry.file_size for entry in wanted) > MAX_BYTES:
                raise Refused("The evidence is too large")
            for entry in wanted:
                (folder / entry.filename).write_bytes(file.read(entry))
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as error:
        raise Refused("The evidence cannot be read") from error


def read_run(folder: Path, number: int, commit: str) -> Run:
    """The results in the form that everything after this relies on."""
    run = Run({name: (folder / name).read_text(encoding="utf-8", errors="replace") for name in RUN_FILES if (folder / name).is_file()})
    try:
        if str(run.info["githubRun"]) != str(number) or run.info["testsCommit"] != commit:
            raise Refused("The evidence belongs to another run")
        if not run.outcomes:
            raise Refused("The evidence has no test results")
        good = isinstance(run.version, str | None) and all(
            (test["id"] is None or re.fullmatch(r"TC-\d+", test["id"])) and isinstance(test["outcome"], str) and isinstance(test["title"], str)
            and isinstance(test["errors"], list) and all(isinstance(error, str) for error in test["errors"])
            and (test["diagnostics"] is None or isinstance(test["diagnostics"]["healthy"], bool))
            for test in run.tests
        )  # fmt: skip
        good = good and all(isinstance(entry["id"], str) and isinstance(entry["status"], str) for entry in run.cases)
    except (KeyError, TypeError, AttributeError) as error:
        raise Refused("The evidence cannot be read") from error
    if not good:
        raise Refused("The evidence cannot be read")
    return run


def short(errors: list[str]) -> str:
    text = " ".join(errors[0].split()) if errors else "no error text"
    return text if len(text) <= 300 else f"{text[:300]} (cut)"


class Watcher:
    """watch.json holds what was handled. Without the file, all runs that ended before now are left alone."""

    def __init__(self, github):
        self.github = github
        self.runs_folder = start.ROOT / "agent-runs"
        self.file = self.runs_folder / "watch.json"
        self.state = json.loads(self.file.read_text(encoding="utf-8")) if self.file.is_file() else None

    # What was handled

    def save(self) -> None:
        write_whole(self.file, self.state)

    def mark(self, number: int, state: str) -> None:
        self.state["runs"][str(number)] = state
        self.save()

    def load(self) -> None:
        if self.state is None:
            ended = {str(run["id"]): "before the first start" for run in self.finished()}
            self.state = {"runs": ended, "questions": {}}
            self.save()

    # GitHub

    def get(self, path: str) -> dict:
        return json.loads(self.github.actions(TESTS, path))

    def is_manual(self, run: dict) -> bool:
        return (run["status"] == "completed" and run["event"] == "workflow_dispatch" and run["head_branch"] == "main"
                and run["path"] == f".github/workflows/{WORKFLOW}"
                and (run["head_repository"] or {}).get("full_name") == f"{self.github.owner}/{TESTS}")  # fmt: skip

    def finished(self) -> list[dict]:
        # shortcut: the newest 100 runs, read further pages when more can end while the watcher is off
        runs = self.get(f"workflows/{WORKFLOW}/runs?event=workflow_dispatch&branch=main&status=completed&per_page=100")["workflow_runs"]
        return [run for run in reversed(runs) if self.is_manual(run)]

    def download(self, run: dict, folder: Path) -> Run:
        found = self.get(f"runs/{run['id']}/artifacts?name=evidence")["artifacts"]
        if len(found) != 1 or found[0]["expired"]:
            raise Refused("The evidence is missing")
        if found[0]["size_in_bytes"] > MAX_BYTES:
            raise Refused("The evidence is too large")
        unpack(self.github.actions(TESTS, f"artifacts/{found[0]['id']}/zip"), folder)
        result = read_run(folder, run["id"], run["head_sha"])
        # Before any of its text is shown.
        start.check_secrets(folder)
        return result

    # Findings

    def findings(self) -> list[Finding]:
        """On main, on the branches of drafts, and on this computer. The first one with a number counts."""
        found: dict[str, Finding] = {}

        def add(content: str, outcomes: str | None) -> None:
            finding = json.loads(content)
            run = json.loads(outcomes) if outcomes else {"version": None, "tests": []}
            cases = [finding["case"], *(also["case"] for also in finding.get("alsoCases", []))]
            failures = [(test["id"], run["version"], test["errors"]) for test in run["tests"] if test["id"] in cases]
            found.setdefault(finding["id"], Finding(finding["id"], failures, finding["causes"]))

        root = start.ROOT
        fetch(root)
        drafts = "refs/remotes/origin/bot/finding-"
        for ref in ["refs/remotes/origin/main", *git(root, "for-each-ref", "--format=%(refname)", f"{drafts}*").split()]:
            own = ref.removeprefix(drafts).upper() if ref.startswith(drafts) else r"F-\d+"
            files = git(root, "ls-tree", "-r", "--name-only", ref, "--", "findings").splitlines()
            for path in files:
                if re.fullmatch(rf"findings/{own}/finding\.json", path):
                    results = path.replace("finding.json", "evidence/outcomes.json")
                    add(git(root, "show", f"{ref}:{path}"), git(root, "show", f"{ref}:{results}") if results in files else None)
        for path in [*sorted(root.glob("findings/F-*/finding.json")), *sorted(self.runs_folder.glob("*/output/F-*/draft/finding.json"))]:
            results = path.parent / "evidence" / "outcomes.json"
            add(path.read_text(encoding="utf-8"), results.read_text(encoding="utf-8") if results.is_file() else None)
        return list(found.values())

    def next_number(self, findings: list[Finding]) -> int:
        folders = [*start.ROOT.glob("findings/F-*"), *self.runs_folder.glob("*/output/F-*")]
        names = [*(finding.id for finding in findings), *(folder.name for folder in folders)]
        return 1 + max((int(name[2:]) for name in names if re.fullmatch(r"F-\d+", name)), default=0)

    # Messages

    def send(self, kind: str, run: int, text: str, **more) -> str:
        id = f"{run}-{uuid4().hex[:12]}"
        write_whole(self.runs_folder / "inbox" / f"{id}.json", {"id": id, "kind": kind, "run": run, "text": f"{text}\n\n{run_link(self.github.owner, TESTS, run)}", **more})
        print(f"{datetime.now():%Y-%m-%d %H:%M} Run {run}: {kind}. {text.splitlines()[0]}", flush=True)
        return id

    def ask(self, run: int, text: str) -> None:
        self.state["questions"][self.send("question", run, f"{text}\n\nInvestigate starts the agent. It costs at most {HIGHEST_COST}.")] = run

    def take_answers(self) -> None:
        """An agreement is stored first, so that an outage cannot lose it."""
        for id, run in list(self.state["questions"].items()):
            try:
                answer = json.loads((self.runs_folder / "inbox" / f"{id}.answer.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(answer, dict) and answer.get("id") == id and answer.get("answer") == "investigate":
                del self.state["questions"][id]
                self.state.setdefault("agreed", {})[str(run)] = {"message": id, "time": str(answer.get("time"))}
                self.mark(run, "agreed")

    # One round

    def poll(self) -> None:
        """The next poll tries again what GitHub did not answer."""
        try:
            self.load()
            for number, state in list(self.state["runs"].items()):
                if state == "working":
                    self.ask(int(number), "The watcher was stopped during the analysis. Its result may be incomplete.")
                    self.mark(int(number), "handled")
            self.take_answers()
            agreed = [self.get(f"runs/{number}") for number, state in self.state["runs"].items() if state == "agreed"]
            for run in [*agreed, *(run for run in self.finished() if str(run["id"]) not in self.state["runs"])]:
                self.handle(run)
        except (Unavailable, NotAllowed) as error:
            print(f"{error}. Trying again later", file=sys.stderr, flush=True)

    def handle_named(self, number: int) -> None:
        self.load()
        if self.state["runs"].get(str(number)) not in (None, "before the first start"):
            raise Refused(f"Run {number} was handled already")
        run = self.get(f"runs/{number}")
        if not self.is_manual(run):
            raise Refused(f"Run {number} is not a finished run of Checks that was started by hand on main")
        self.handle(run)

    def handle(self, run: dict) -> None:
        number = run["id"]
        agreed = self.state["runs"].get(str(number)) == "agreed"
        if run["conclusion"] not in ("success", "cancelled", "skipped", "neutral"):
            folder = start.new_folder()
            try:
                self.decide(run, folder, agreed)
            except (Unavailable, NotAllowed):
                raise
            except Refused as reason:
                self.send("alert", number, f"No analysis was started. {reason}")
            except Exception as error:
                self.send("alert", number, f"The watcher failed: {type(error).__name__}: {error}"[:500])
            finally:
                # Without an analysis no copy stays here; it may hold a secret.
                if not (folder / "output").is_dir():
                    shutil.rmtree(folder)
        self.mark(number, "handled")

    def decide(self, run: dict, folder: Path, agreed: bool) -> None:
        """The rows of FR-024, in their order."""
        result = self.download(run, folder / "evidence")
        head = f"Chatwoot {result.version or 'of an unknown version'}"
        failed = [test for test in result.tests if test["outcome"] != "passed"]
        cases = [test for test in failed if test["id"]]

        def line(test: dict, what: str) -> str:
            return f"- {test['id'] or test['title']}: {what}"

        down = next((test for test in failed if test["id"] is None or (test["diagnostics"] and not test["diagnostics"]["healthy"])), None)
        if down:
            state = down["diagnostics"] or {}
            details = f"HTTP status: {state.get('status')}. {str(state.get('body') or '')[:300]}" if state else "Its state was not recorded."
            tests = [line(test, f"{test['outcome']}, {short(test['errors'])}") for test in failed]
            self.send("alert", run["id"], "\n".join([f"{head}: the application was not healthy. {details}", *tests]))
            return
        seen = {test["id"] for test in result.tests}
        absent = [f"- {entry['id']}: no result" for entry in result.cases if entry["status"] != "planned" and entry["id"] not in seen]
        if not cases:
            self.send("alert", run["id"], "\n".join([f"{head}: the run failed, but no test failed.", *absent]))
            return

        findings = self.findings()

        def known(test: dict) -> str | None:
            # Two failures without an error text are not known to be the same.
            same = (test["id"], result.version, test["errors"])
            return next((finding.id for finding in findings if result.version and test["errors"] and same in finding.failures), None)

        lines = {test["id"]: line(test, f"known, {known(test)}" if known(test) else f"new, {short(test['errors'])}") for test in cases}
        new = [test["id"] for test in cases if not known(test)]
        if not new:
            self.send("known", run["id"], "\n".join([f"{head}: every failure is known.", *lines.values(), *absent]))
            return
        if len(new) > MOST_FAILURES and not agreed:
            return self.ask(run["id"], "\n".join([f"{head}: {len(new)} new failures.", *lines.values(), *absent]))
        self.analyse(run["id"], folder, result, new, findings, head, lines, absent)

    def analyse(self, number: int, folder: Path, result: Run, new: list[str], findings: list[Finding], head: str, lines: dict, absent: list[str]) -> None:
        evidence, output = folder / "evidence", folder / "output"
        fetch(start.ROOT / TESTS)
        for case in new:
            (evidence / "specs" / case).mkdir(parents=True)
            start.add_spec(evidence, case, evidence / "specs" / case)
        known = [{"finding": finding.id, "case": case, "version": version, "route": finding.causes[0]["route"],
                  "summary": finding.causes[0]["summary"], "errors": errors}
                 for finding in findings for case, version, errors in finding.failures[:1] if result.version and version == result.version]  # fmt: skip
        write_whole(evidence / "known.json", known)
        start.check_secrets(evidence)

        output.mkdir()
        agreement = self.state.get("agreed", {}).pop(str(number), None)
        # From here on a restart must not spend money again without the owner.
        self.mark(number, "working")
        if agreement:
            with (output / "run.jsonl").open("a", encoding="utf-8") as record:
                record.write(json.dumps({"at": agreement["time"], "step": "answer", "round": 0, "result": "investigate", "message": agreement["message"]}) + "\n")
        reason = "The container gave no result"
        try:
            arguments = ["--cases", *new, "--finding", f"F-{self.next_number(findings):03}"]
            start.run_container(evidence, output, arguments, module="root_cause.group", seconds=start.CONTAINER_SECONDS * len(new))
        except subprocess.TimeoutExpired:
            reason = "The time limit is reached"
        except (subprocess.CalledProcessError, OSError) as error:
            reason = f"The container did not start: {error}"
        done = json.loads((output / "result.json").read_text(encoding="utf-8")) if (output / "result.json").is_file() else {}
        tests = {**{case: {"result": "not analysed", "reason": done.get("reason") or reason} for case in new}, **done.get("tests", {})}

        drafts = []
        for case, test in tests.items():
            if test["result"] == "analysed":
                draft = output / test["finding"] / "draft"
                if self.finish(draft, evidence, case):
                    drafts.append(draft)
                    continue
                for other in tests.values():
                    if other.get("finding") == draft.parent.name:
                        other.update(result="not analysed", reason=f"{draft.parent.name} did not pass the finding check")
        for case, test in tests.items():
            what = {"analysed": f"explained, {test.get('finding')}", "same cause": f"same cause, {test.get('finding')}, \"{test.get('quote')}\""}
            lines[case] = f"- {case}: {what.get(test['result']) or 'not analysed, ' + str(test.get('reason'))}"
        overview = "\n".join(["Tests of this run:", *lines.values(), *absent])
        for draft in drafts:
            self.send("analysis", number, f"{self.describe(draft, head)}\n\n{overview}", finding=draft.parent.name, fingerprint=fingerprint(draft))
        if any(test["result"] == "not analysed" for test in tests.values()):
            self.ask(number, f"{head}: some tests were not analysed.\n{overview}")
        elif not drafts:
            self.send("known", number, f"{head}: every failure is known.\n{overview}")

    def finish(self, draft: Path, evidence: Path, case: str) -> bool:
        """Adds the evidence of this case and checks the draft, as start.py does."""
        start.copy_run(evidence, draft / "evidence")
        for path in (evidence / "specs" / case).glob("*.md"):
            shutil.copyfile(path, draft / "evidence" / path.name)
        readable.write(draft)
        if start.check_finding(draft):
            return True
        # Under another name it explains no later failure.
        draft.rename(draft.with_name("refused"))
        return False

    def describe(self, draft: Path, head: str) -> str:
        finding = json.loads((draft / "finding.json").read_text(encoding="utf-8"))
        causes = finding["causes"]
        parts = [f"{finding['id']}, {finding['case']}, {head}"]
        parts += [f"{number}. {readable.name(cause)}\n{cause['summary']}" for number, cause in enumerate(causes, 1)]
        if next_check := causes[0].get("nextCheck"):
            parts.append(f"Next check: {next_check}")
        if any(cause["route"] == "product-defect" for cause in causes):
            parts.append("If this could be a new, non-public vulnerability, keep it private and report it privately.")
        return "\n\n".join(parts)


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Tells the owner what happened after each failed test run.")
    parser.add_argument("--run", type=int, help="handle only this run, now, also if it ended before the first start")
    options = parser.parse_args(arguments)
    # The system frees the port also after a crash. Two watchers would pay twice.
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        print("Refused: a watcher is running already")
        return 2
    try:
        watcher = Watcher(TestRuns(*keys()))
        if options.run:
            watcher.handle_named(options.run)
            return 0
        print("Waiting for failed runs. Stop with Ctrl+C", flush=True)
        while True:
            watcher.poll()
            time.sleep(SECONDS_BETWEEN_POLLS)
    except (Refused, NotAllowed, Unavailable) as reason:
        print(f"Refused: {reason}")
        return 2
    except KeyboardInterrupt:
        return 0
    finally:
        lock.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
