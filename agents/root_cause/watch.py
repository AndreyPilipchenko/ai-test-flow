"""Waits for failed test runs and tells the owner what happened. Starts the root cause agent only where FR-024 allows it.

Runs on the owner's computer. It writes messages to agent-runs/inbox/, and publishes a draft only after
the owner pressed Continue. See agents/README.md.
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
import threading
import time
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "agents")]
from root_cause import readable, start, stats  # noqa: E402
from root_cause.evidence import RUN_FILES, Refused, Run  # noqa: E402
from root_cause.publish import Drafts, GitHub, NotAllowed, Unavailable  # noqa: E402

TESTS = "ai-test-flow-tests"
WORKFLOW = "checks.yml"
SECONDS_BETWEEN_POLLS = 60
MAX_BYTES = 100_000_000
# Without a question first.
MOST_FAILURES = 3
HIGHEST_COST = "6 US dollars"
LOCK_PORT = 47653
# Also how long a question for statistics waits.
SECONDS_BETWEEN_SIGNS = 5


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


def answer_stats(inbox: Path) -> None:
    """Answers /stats from the stored records. It changes nothing, so it needs no open message."""
    for path in inbox.glob("stats-*.answer.json"):
        id = path.name.removesuffix(".answer.json")
        # The answer has the same id, so its file shows that the question was answered.
        if not re.fullmatch(r"stats-[0-9a-f]{12}", id) or (inbox / f"{id}.json").exists():
            continue
        try:
            question = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if not isinstance(question, dict):
            continue
        finding = question.get("finding")
        if question.get("id") != id or question.get("answer") != "stats" or not isinstance(finding, str) or not re.fullmatch(r"(F-\d+)?", finding, re.ASCII):
            continue
        try:
            text = stats.report(inbox.parent, finding or None) or f"No analysis{f' of {finding}' if finding else ''} is stored on this computer."
        except Exception as error:
            text = f"The stored analysis cannot be read: {type(error).__name__}"
        write_whole(inbox / f"{id}.json", {"id": id, "kind": "stats", "run": 0, "text": text})


def show_alive(file: Path, stop: threading.Event) -> None:
    """Lets the bot see that the watcher runs, and answers /stats, also during a long analysis."""
    while not stop.is_set():
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
            answer_stats(file.parent)
        except OSError as error:
            print(f"The bot cannot reach the watcher: {type(error).__name__}", file=sys.stderr, flush=True)
        stop.wait(SECONDS_BETWEEN_SIGNS)
    file.unlink(missing_ok=True)


def short(errors: list[str]) -> str:
    text = " ".join(errors[0].split()) if errors else "no error text"
    return text if len(text) <= 300 else f"{text[:300]} (cut)"


class Watcher:
    """watch.json holds what was handled. Without the file, all runs that ended before now are left alone."""

    def __init__(self, github, drafts):
        self.github = github
        self.drafts = drafts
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
        write_whole(self.runs_folder / "inbox" / f"{id}.json", {"id": id, "kind": kind, "run": run, "text": text, **more})
        print(f"{datetime.now():%Y-%m-%d %H:%M} Run {run}: {kind}. {text.splitlines()[0]}", flush=True)
        return id

    def ask(self, run: int, text: str, kind: str = "question") -> None:
        self.state["questions"][self.send(kind, run, f"{text}\n\nInvestigate starts the agent. It costs at most {HIGHEST_COST}.")] = run

    def answer_to(self, id: str) -> dict:
        """The owner's answer to a message, or nothing."""
        try:
            answer = json.loads((self.runs_folder / "inbox" / f"{id}.answer.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return answer if isinstance(answer, dict) and answer.get("id") == id else {}

    def take_answers(self) -> None:
        """An agreement is stored first, so that an outage cannot lose it."""
        for id, analysis in list(self.state.get("analyses", {}).items()):
            answer = self.answer_to(id)
            if answer.get("answer") in ("continue", "keep-private") and answer.get("fingerprint") == analysis["fingerprint"]:
                done = self.act(answer["answer"], analysis)
                # Afterwards, so that a stop in between only repeats the work, which changes nothing twice.
                output = self.runs_folder / analysis["output"]
                if output.is_dir():
                    with (output / "run.jsonl").open("a", encoding="utf-8") as record:
                        record.write(json.dumps({"at": str(answer.get("time")), "step": "answer", "round": 0, "result": answer["answer"],
                                                 "finding": analysis["finding"], "message": id, "done": done}) + "\n")  # fmt: skip
                del self.state["analyses"][id]
                self.save()
        for id, run in list(self.state["questions"].items()):
            answer = self.answer_to(id)
            if answer.get("answer") == "investigate":
                del self.state["questions"][id]
                self.state.setdefault("agreed", {})[str(run)] = {"message": id, "time": str(answer.get("time"))}
                self.mark(run, "agreed")

    def take_retests(self) -> None:
        """Investigate in a request to close a bug. The file only names a run; whether it may be analysed is checked here."""
        for path in sorted((self.runs_folder / "inbox").glob("retest-*.answer.json")):
            id = path.name.removesuffix(".answer.json")
            if id in self.state.setdefault("retests", []):
                continue
            answer = self.answer_to(id)
            number, cases = answer.get("run"), answer.get("cases")
            good = (answer.get("answer") == "investigate" and type(number) is int and id == f"retest-{number}" and isinstance(cases, list) and cases
                    and all(isinstance(case, str) and re.fullmatch(r"TC-\d+", case, re.ASCII) for case in cases))  # fmt: skip
            if not good:
                continue
            run = self.get(f"runs/{number}")
            self.state["retests"].append(id)
            if not self.is_manual(run):
                self.save()
                self.send("notice", number, "No analysis was started. This is not a finished run of Checks that was started by hand on main.")
                continue
            self.state.setdefault("agreed", {})[str(number)] = {"message": id, "time": str(answer.get("time")), "cases": cases}
            self.mark(number, "agreed")
            self.handle(run)

    def offer(self, run: int, draft: Path, head: str, overview: str, first: str = "") -> None:
        """Shows a finished analysis and remembers exactly which draft was shown."""
        finding, checksum = draft.parent.name, fingerprint(draft)
        text = "\n\n".join([*([first] if first else []), self.describe(draft, head), overview])
        id = self.send("analysis", run, text, finding=finding, fingerprint=checksum)
        self.state.setdefault("analyses", {})[id] = {"run": run, "finding": finding, "fingerprint": checksum, "head": head, "overview": overview,
                                                     "output": draft.parent.parent.relative_to(self.runs_folder).as_posix()}  # fmt: skip
        self.save()

    def act(self, answer: str, analysis: dict) -> bool:
        """Does what the owner chose, and says what happened. False if the draft stays where it is against their wish."""
        run, finding = analysis["run"], analysis["finding"]
        draft = self.runs_folder / analysis["output"] / finding / "draft"
        place = f"agent-runs/{draft.relative_to(self.runs_folder).as_posix()}"
        if answer == "keep-private":
            self.send("notice", run, f"{finding} was not published, and nothing was deleted. The draft is in {place}", finding=finding)
            return True
        try:
            if not (draft / "finding.json").is_file():
                raise Refused("The draft is gone")
            if fingerprint(draft) != analysis["fingerprint"]:
                readable.write(draft)
                if not start.check_finding(draft):
                    raise Refused(f"The draft was changed and does not pass the finding check. It is in {place}")
                start.check_secrets(draft)
                self.offer(run, draft, analysis["head"], analysis["overview"], "The draft was changed after the last message, so nothing was published. This is the draft now.")
                return False
            start.check_secrets(draft)
        except Exception as error:
            reason = str(error) if isinstance(error, Refused) else f"The draft cannot be read: {type(error).__name__}"
            self.send("notice", run, f"{finding} was not published. {reason}", finding=finding)
            return False
        routes = [cause["route"] for cause in json.loads((draft / "finding.json").read_text(encoding="utf-8"))["causes"]]
        action = "task" if routes[0] == "unknown" else "file" if "product-defect" in routes else None
        try:
            self.drafts.publish(draft, finding, action)
        except Exception as error:
            reason = str(error) if isinstance(error, (NotAllowed, Unavailable)) else type(error).__name__
            self.offer(run, draft, analysis["head"], analysis["overview"], f"Publishing failed: {reason}. The draft is still on your computer, and you can press Continue again.")
            return False
        follows = {"task": "A request to create its task follows.", "file": "A request to file its bug follows.", None: "Nothing more is requested for this cause."}
        self.send("notice", run, f"{finding} is published on the branch bot/finding-{finding.lower()}. {follows[action]}", finding=finding)
        return True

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
            # Last, so that a run that GitHub no longer has cannot stop the others.
            self.take_retests()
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
        # Only after Investigate in a request to close a bug.
        named = self.state["agreed"][str(run["id"])].get("cases") if agreed else None
        new = [test["id"] for test in cases if not known(test) and (not named or test["id"] in named)]
        if not new and named:
            self.send("notice", run["id"], "\n".join([f"{head}: nothing is left to analyse.", *lines.values(), *absent]))
            return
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
            self.offer(number, draft, head, overview)
        if any(test["result"] == "not analysed" for test in tests.values()):
            self.ask(number, f"{head}: some tests were not analysed.\n{overview}", "remaining" if drafts else "question")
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
    stop, signs = threading.Event(), None
    # The system frees the port also after a crash. Two watchers would pay twice.
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        print("Refused: a watcher is running already")
        return 2
    try:
        watcher = Watcher(TestRuns(*keys()), Drafts(*keys()))
        if options.run:
            watcher.handle_named(options.run)
            return 0
        print("Waiting for failed runs. Stop with Ctrl+C", flush=True)
        signs = threading.Thread(target=show_alive, args=(watcher.runs_folder / "inbox" / "watcher.alive", stop))
        signs.start()
        while True:
            watcher.poll()
            time.sleep(SECONDS_BETWEEN_POLLS)
    except (Refused, NotAllowed, Unavailable) as reason:
        print(f"Refused: {reason}")
        return 2
    except KeyboardInterrupt:
        return 0
    finally:
        stop.set()
        # Before the lock, so that it cannot remove the sign of the next watcher.
        if signs:
            signs.join()
        lock.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
