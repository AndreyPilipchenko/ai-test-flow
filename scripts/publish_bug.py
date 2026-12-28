"""Files or closes one bug, or creates one investigation task, in Azure DevOps after the owner approved its exact text in Slack.

Contracts: docs/features/001-bug-approval/contracts/publish-command.md and 004-slack-approvals/contracts/approval.md
Usage: python3 scripts/publish_bug.py preview|write
"""
import base64
import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from check_finding import check_finding, read, read_json
from masking import Masking

GATE = "azure-devops"
APPROVAL_BOT = "ai-test-flow-approvals"
AGENT_BOT = "ai-test-flow-bot-ap[bot]"
MAX_DRAFT_BYTES = 20_000_000
TEST_WORKFLOW = ".github/workflows/checks.yml"
RERUN_WORKFLOW = ".github/workflows/rerun.yml"
CLOSED = "Done"
KINDS = {"file": "file-bug", "close": "close-bug", "task": "create-task"}
HEADINGS = {"file": "File a new bug", "close": "Close the bug", "task": "Create an investigation task"}
TIMEOUT = 30


class Stop(Exception):
    """A plain reason to stop. Its message is safe to show."""


class AzureError(Exception):
    def __init__(self, status: int | None):
        super().__init__("Azure DevOps did not answer" if status is None else f"Azure DevOps answered HTTP {status}")
        self.status = status


@dataclass
class Context:
    root: Path
    repository_url: str  # where drafts are fetched from
    github_api: str
    azure_api: str
    env: dict[str, str]
    download_evidence: Callable[[str, Path], None]

    @property
    def repository(self) -> str:
        return self.env.get("GITHUB_REPOSITORY", "")

    @property
    def test_repository(self) -> str:
        """Only runs of the test repository are proof."""
        return f"{self.env.get('GITHUB_REPOSITORY_OWNER')}/ai-test-flow-tests"

    def run_link(self, run: str, repository: str) -> str:
        return f"{self.env.get('GITHUB_SERVER_URL')}/{repository}/actions/runs/{run}"

    def test_run_link(self, run: str) -> str:
        return self.run_link(run, self.test_repository)

    def finding_page(self, commit: str, finding: str) -> str:
        return f"{self.env.get('GITHUB_SERVER_URL')}/{self.repository}/blob/{commit}/findings/{finding}"


@dataclass
class Evidence:
    text: str
    outcomes: dict[str, Any]
    cases: list[dict[str, Any]]
    attempt: int


@dataclass
class Request:
    """What the owner decides about, without the explanation."""

    title: str
    text: str
    test_run: str
    version: str
    warnings: list[dict[str, Any]]
    investigate: list[str]  # failures without a finding; Slack offers Investigate for them


@dataclass
class Preview:
    finding: str
    action: str
    title: str
    text: str
    test_run: str
    version: str
    commit: str
    content: str  # the file preview.json
    fingerprint: str  # and its SHA-256


# GitHub

def github(context: Context, path: str, repository: str | None = None) -> Any:
    headers = {"Authorization": f"Bearer {context.env.get('GH_TOKEN')}", "Accept": "application/vnd.github+json"}
    request = urllib.request.Request(f"{context.github_api}/repos/{repository or context.repository}{path}", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        error.close()
        raise Stop(f"GitHub answered HTTP {error.code} for {path}") from None


def check_starter(env: dict[str, str]) -> None:
    if env.get("GITHUB_REF") != "refs/heads/main":
        raise Stop("Start this from main")

    def started_by(login: str | None, event: str) -> bool:
        return bool(login) and env.get("GITHUB_ACTOR") == env.get("GITHUB_TRIGGERING_ACTOR") == login and env.get("GITHUB_EVENT_NAME") == event

    by_agent = env.get("ACTION") in ("file", "task") and started_by(AGENT_BOT, "repository_dispatch")
    if not by_agent and not started_by(env.get("GITHUB_REPOSITORY_OWNER"), "workflow_dispatch"):
        raise Stop("Only the repository owner may start this, or the agent bot to file a bug or create a task")


def check_gate(context: Context) -> None:
    """The approval means nothing if someone loosened the environment, so check it every time."""
    settings = github(context, f"/environments/{GATE}")
    branches = github(context, f"/environments/{GATE}/deployment-branch-policies")["branch_policies"]
    rules = github(context, f"/environments/{GATE}/deployment_protection_rules")["custom_deployment_protection_rules"]
    strict = (
        settings.get("can_admins_bypass") is False
        and all(rule["type"] == "branch_policy" for rule in settings["protection_rules"])
        and [rule["app"]["slug"] for rule in rules if rule["enabled"]] == [APPROVAL_BOT]
        and (settings.get("deployment_branch_policy") or {}).get("custom_branch_policies") is True
        and [(branch.get("name"), branch.get("type")) for branch in branches] == [("main", "branch")]
    )
    if not strict:
        raise Stop(f'The approval gate "{GATE}" must have the approval bot as only approver, allow only main, and not let admins skip it')


def fetch_evidence(context: Context, number: str) -> Evidence:
    """The evidence of a manual run on main of the test repository, straight from GitHub."""
    repository = context.test_repository
    run = github(context, f"/actions/runs/{number}", repository)
    if run.get("path") == RERUN_WORKFLOW:
        raise Stop(f"Run {number} is a rerun, which only shows whether a failure is stable. Start {TEST_WORKFLOW} by hand on main")
    expected = {"event": "workflow_dispatch", "status": "completed", "head_branch": "main", "path": TEST_WORKFLOW}
    if any(run.get(name) != value for name, value in expected.items()) or (run.get("head_repository") or {}).get("full_name") != repository:
        raise Stop(f"Run {number} is not a finished manual run of {TEST_WORKFLOW} on main of {repository}")
    try:
        with tempfile.TemporaryDirectory(prefix="evidence-") as name:
            folder = Path(name)
            context.download_evidence(number, folder)
            text = read(folder / "outcomes.json")
            source = read_json(folder / "run.json")
            if str(source.get("githubRun")) != number or source.get("testsCommit") != run["head_sha"]:
                raise Stop(f"The evidence of run {number} names another run or commit")
            cases = read_json(folder / "cases.json") if (folder / "cases.json").exists() else []
            return Evidence(text, json.loads(text), cases, run.get("run_attempt") or 1)
    except Stop:
        raise
    except Exception:
        raise Stop(f"Run {number} has no usable evidence; it may have expired") from None


def copy_draft(context: Context, finding: str, target: Path) -> str:
    """Copies a draft from its bot branch into a folder of its own. Git reads it as data; nothing in it is run."""
    branch = f"bot/finding-{finding.lower()}"

    def git(*arguments: str) -> bytes:
        return subprocess.run(["git", *arguments], cwd=context.root, check=True, capture_output=True).stdout

    def listed(*arguments: str) -> list[str]:
        return [line for line in git(*arguments).decode(errors="replace").split("\0") if line]

    try:
        git("fetch", "--quiet", "--no-tags", context.repository_url, f"refs/heads/{branch}")
    except subprocess.CalledProcessError:
        raise Stop(f"{finding} is neither on main nor on the branch {branch}") from None
    commit = git("rev-parse", "FETCH_HEAD").decode().strip()
    own = f"findings/{finding}/"
    if any(not path.startswith(own) for path in listed("diff", "--name-only", "--no-renames", "-z", f"HEAD...{commit}")):
        raise Stop(f"The draft changes files outside {own}")

    files: dict[str, str] = {}
    total = 0
    for line in listed("ls-tree", "-r", "-l", "-z", commit, "--", own):
        details, path = line.split("\t", 1)
        mode, kind, blob, size = details.split()
        if (mode, kind) != ("100644", "blob") or not re.fullmatch(r"[A-Za-z0-9_./-]+", path):
            raise Stop("The draft may contain only ordinary files with simple names")
        files[path] = blob
        total += int(size)
    if any(path.startswith(f"{own}receipts/") for path in files):
        raise Stop("A draft cannot bring its own receipt")
    if total > MAX_DRAFT_BYTES:
        raise Stop("The draft is too large")
    for path, blob in files.items():
        (target / path).parent.mkdir(parents=True, exist_ok=True)
        (target / path).write_bytes(git("cat-file", "blob", blob))
    return commit


# Preview

def also_cases(finding: dict[str, Any]) -> list[str]:
    return [also["case"] for also in finding.get("alsoCases") or []]


def item(text: Any = "", quote: Any = "", name: str = "", link: str = "") -> dict[str, str]:
    return {"text": str(text), "quote": str(quote), "name": name, "link": link}


def section(title: str, items: list[dict[str, str]], folded: bool = True) -> list[dict[str, Any]]:
    return [{"title": title, "folded": folded, "items": items}] if items else []


def finding_file(folder: Path) -> str:
    return "finding.md" if (folder / "finding.md").exists() else "finding.json"


def describing_finding(root: Path, version: str, test: dict[str, Any]) -> str | None:
    """The finding on main that describes exactly this failure."""
    # Two failures without an error text are not known to be the same.
    if not test.get("errors"):
        return None
    for path in sorted(root.glob("findings/F-*/finding.json")):
        finding = read_json(path)
        evidence = path.parent / "evidence" / "outcomes.json"
        run = read_json(evidence) if evidence.exists() else {"tests": []}
        if run.get("version") != version or test["id"] not in [finding.get("case"), *also_cases(finding)]:
            continue
        if any(known.get("id") == test["id"] and known.get("errors") == test["errors"] for known in run["tests"]):
            return finding.get("id")
    return None


def other_failures(context: Context, own: list[str], evidence: Evidence, test_run: str) -> tuple[list[str], list[dict[str, Any]], list[str]]:
    """Notes, warnings and cases to investigate, for tests of the retest that did not pass and do not belong to this finding."""
    tests = evidence.outcomes["tests"]
    others = []
    for test in tests:
        if test["outcome"] != "passed" and test["id"] not in own:
            what = "failed" if test["outcome"] == "failed" else f"ended with {test['outcome']}"
            others.append((test["id"], what, test.get("errors") or [], describing_finding(context.root, evidence.outcomes["version"], test), True))
    results = [test["id"] for test in tests]
    others += [(case["id"], "has no result", [], None, False) for case in evidence.cases if case["status"] != "planned" and case["id"] not in results]

    notes, warnings, investigate = [], [], []
    for case, what, errors, finding, has_result in others:
        notes.append(f"Not part of this bug: {case} {what}, {f'see {finding}' if finding else 'no finding yet'}")
        if finding:
            title = f"{case} also {what}. {finding} describes it"
            page = f"{context.finding_page(context.env.get('GITHUB_SHA', ''), finding)}/{finding_file(context.root / 'findings' / finding)}"
            first = item(name=finding, link=page)
        else:
            title = f"Warning: {case} also {what}, and no finding describes it"
            next_step = f"To find the cause, press Investigate. It starts the root cause agent for {case}" if has_result else "There is no result to analyse"
            first = item(f"Approve only if this is a different problem. {next_step}.")
            investigate += [case] if has_result else []
        quotes = [item(quote=error, name=f"Retest, run {test_run}", link=context.test_run_link(test_run)) for error in errors]
        warnings += section(title, [first, *quotes], False)
    return notes, warnings, investigate


def explain(context: Context, folder: Path, finding: dict[str, Any], commit: str) -> tuple[list[dict[str, Any]], dict[str, str], str]:
    """What helps to decide, with an address for every quote and file. All addresses are made here."""
    evidence = folder / "evidence"
    base = context.finding_page(commit, finding["id"])
    texts = {path.relative_to(evidence).as_posix(): read(path) for path in evidence.rglob("*") if path.is_file()}

    def address(file: str, line: int | None = None) -> str:
        plain = "?plain=1" if file.endswith(".md") else ""
        return f"{base}/evidence/{file}{f'{plain}#L{line}' if line else ''}"

    def short(file: str) -> str:
        return re.sub(r"(^|/)logs/", r"\1", file, count=1)

    def line_of(text: str, position: int) -> int:
        return text.count("\n", 0, position) + 1

    def cite(source: dict[str, Any], start: int = 0) -> dict[str, str]:
        file, text = source["file"], texts[source["file"]]
        line = line_of(text, text.index(source["quote"], start))
        return item(quote=source["quote"], name=f"{short(file)}, line {line}", link=address(file, line))

    def show(files: list[str]) -> list[dict[str, str]]:
        return [item(name=f"{short(file)}, {len(texts[file].rstrip().split(chr(10)))} lines", link=address(file)) for file in files]

    tests = json.loads(texts["outcomes.json"])["tests"]
    errors = next((test.get("errors") or [] for test in tests if test["id"] == finding["case"]), [])
    context_sections = section("What the test reported", [item(quote=error) for error in errors], False)
    for index, cause in enumerate(finding["causes"], 1):
        route = cause["route"].replace("-", " ").capitalize()
        context_sections += section(f"Cause {index}: {route}, {cause['confidence']}", [item(cause["summary"])], False)
        if cause.get("proof"):
            context_sections += section("Why it is confirmed", [item(cause["proof"]["check"]), *map(cite, cause["proof"]["evidence"])], False)
        for title, name in (("Why it is only probable", "whyProbable"), ("What would prove or disprove it", "nextCheck")):
            context_sections += section(title, [item(cause[name])] if cause.get(name) else [], False)
        for word, supports in (("for", True), ("against", False)):
            quotes = [cite(source) for source in cause["evidence"] if (source.get("supports") is True) == supports]
            context_sections += section(f"Speaks {word} it: {len(quotes)}", quotes)
    for also in finding.get("alsoCases") or []:
        # Another test may have failed with the same text, so the search starts at the result of this one.
        result = re.search(rf'"id": ?"{re.escape(also["case"])}"', texts[also["file"]])
        context_sections += section(f"Same cause: {also['case']}", [cite(also, result.start() if result else 0)], False)
    doubts = finding.get("doubts") or []
    logs = [file for file in sorted(texts) if file.endswith(".log")]
    context_sections += section(f"Remaining doubts: {len(doubts)}", [item(doubt) for doubt in doubts])
    context_sections += section("Logs", show(logs))
    context_sections += section("Other evidence", show([file for file in sorted(texts) if file not in logs]))

    spec, cases = texts.get("spec.md", ""), texts.get("test-cases.md", "")
    references = {match[1]: address("spec.md", line_of(spec, match.start())) for match in re.finditer(r"^- \*\*(AC-[0-9]+):\*\*", spec, re.MULTILINE)}
    case_row = re.search(rf"\b{finding['case']}\b", cases) if re.fullmatch(r"TC-[0-9]+", finding["case"]) else None
    if case_row:
        references[finding["case"]] = address("test-cases.md", line_of(cases, case_row.start()))
    spec_id = re.match(r"# (SPEC-[0-9]+)\b", spec)
    if spec_id:
        references[spec_id[1]] = address("spec.md")
    page = references[finding["id"]] = f"{base}/{finding_file(folder)}"
    return context_sections, references, page


def receipt_of(folder: Path, action: str) -> dict[str, Any] | None:
    path = folder / "receipts" / f"{action}.json"
    value = read_json(path) if path.exists() else {}
    return value if value.get("result") == "written" and type(value.get("workItem")) is int else None


def describe(finding: dict[str, Any]) -> list[str]:
    also = also_cases(finding)
    return [f"Finding: {finding['id']}", f"Test case: {finding['case']}", *([f"Other tests with this cause: {', '.join(also)}"] if also else [])]


def request_new(context: Context, action: str, folder: Path, finding: dict[str, Any]) -> Request:
    """A new bug, or a task for an unknown cause."""
    name = finding["id"]
    if context.env.get("RETEST_RUN"):
        raise Stop("Name a retest run only when closing")
    done = receipt_of(folder, action)
    if done:
        raise Stop(f"{name} was already filed as bug {done['workItem']}" if action == "file" else f"{name} already has task {done['workItem']}")
    evidence = folder / "evidence"
    test_run = str(read_json(evidence / "run.json").get("githubRun")) if (evidence / "run.json").exists() else ""
    if not re.fullmatch(r"[0-9]+", test_run):
        raise Stop(f"The evidence of {name} names no GitHub run")
    # The finding was written by an agent, so its copy must equal the original.
    original = fetch_evidence(context, test_run)
    if not (evidence / "outcomes.json").exists() or original.text != read(evidence / "outcomes.json"):
        raise Stop(f"outcomes.json of {name} differs from the evidence of run {test_run}")
    version = original.outcomes.get("version") or "unknown"
    heading, _, body = read(folder / ("bug.md" if action == "file" else "task.md")).partition("\n")
    text = [body.strip(), "", *describe(finding), f"{'Affected' if action == 'file' else 'Tested'} version: {version}", f"Test run: {context.test_run_link(test_run)}"]
    return Request(heading.removeprefix("# ").strip(), "\n".join(text), test_run, version, [], [])


def request_close(context: Context, folder: Path, finding: dict[str, Any]) -> Request:
    name, version = finding["id"], finding.get("fixedVersion")
    test_run = context.env.get("RETEST_RUN", "")
    if not re.fullmatch(r"[0-9]+", test_run):
        raise Stop("RETEST_RUN must be the number of the passing run")
    if receipt_of(folder, "close"):
        raise Stop(f"{name} was already closed")
    if not version:
        raise Stop(f"{name} names no fixedVersion")
    evidence = fetch_evidence(context, test_run)
    # GitHub's own button does the same as Rerun: it repeats a run until it passes.
    if evidence.attempt > 1:
        raise Stop(f"Run {test_run} was repeated (attempt {evidence.attempt}), which only shows whether a failure is stable. Start {TEST_WORKFLOW} by hand on main")
    if evidence.outcomes.get("version") != version:
        raise Stop(f"Run {test_run} tested {evidence.outcomes.get('version')}, but the fixed version is {version}")
    own = [finding["case"], *also_cases(finding)]
    for case in own:
        results = [test["outcome"] for test in evidence.outcomes["tests"] if test["id"] == case]
        if not results or any(outcome != "passed" for outcome in results):
            raise Stop(f"{case} did not pass in run {test_run}")
        # A test of an earlier text of the case may pass although the approved case would fail.
        status = next((entry["status"] for entry in evidence.cases if entry["id"] == case), None)
        if not status:
            raise Stop(f"The evidence of run {test_run} does not say whether the test of {case} was up to date")
        if status != "automated":
            raise Stop(f"{case} was {status} in run {test_run}")
    # Tests without a number check the application itself.
    if any(test["id"] is None and test["outcome"] != "passed" for test in evidence.outcomes["tests"]):
        raise Stop(f"The application was not healthy in run {test_run}")
    # The owner decides whether another failure is a different problem. Code cannot know it.
    notes, warnings, investigate = other_failures(context, own, evidence, test_run)
    text = ["Retest passed.", "", *describe(finding), f"Fixed version: {version}", *notes, f"Test run: {context.test_run_link(test_run)}"]
    return Request(f"Close the bug of {name}", "\n".join(text), test_run, version, warnings, investigate)


def preview(context: Context) -> Preview:
    with tempfile.TemporaryDirectory(prefix="draft-") as drafts:
        return build_preview(context, Path(drafts))


def build_preview(context: Context, drafts: Path) -> Preview:
    env = context.env
    check_starter(env)
    name, action = env.get("FINDING", ""), env.get("ACTION", "")
    if not re.fullmatch(r"F-[0-9]+", name):
        raise Stop("FINDING must look like F-001")
    if action not in KINDS:
        raise Stop("ACTION must be file, close or task")
    check_gate(context)

    # A finding on main was reviewed there. Only a new one is read from its bot branch.
    on_main = (context.root / "findings" / name / "finding.json").exists()
    commit = env.get("GITHUB_SHA", "") if on_main else copy_draft(context, name, drafts)
    folder = (context.root if on_main else drafts) / "findings" / name
    if not (folder / "finding.json").exists():
        raise Stop(f"{name} has no finding.json")
    finding = read_json(folder / "finding.json")
    problems = check_finding(folder, finding)
    if finding.get("id") != name:
        problems.append("The id does not match its folder")
    if problems:
        raise Stop(f"{name} fails the finding check: {'; '.join(problems)}")
    unknown = finding["causes"][0]["route"] == "unknown"
    if action == "task" and not unknown:
        raise Stop(f"A task is only for an unknown cause, and {name} has a known one")
    if action == "file" and unknown:
        raise Stop(f"The cause of {name} is unknown. Create a task instead of a bug")
    if action != "task" and all(cause["route"] != "product-defect" for cause in finding["causes"]):
        raise Stop(f"{name} has no product defect as a cause")

    request = request_close(context, folder, finding) if action == "close" else request_new(context, action, folder, finding)
    shown = f"{request.title}\n{request.text}"
    if Masking(env).redact([shown]) != [shown]:
        raise Stop("The text seems to contain a secret")
    sections, references, page = explain(context, folder, finding, commit)
    test_run = context.test_run_link(request.test_run)
    content = json.dumps({
        "kind": KINDS[action], "source": name, "commit": commit, "title": request.title, "text": request.text,
        "context": [*request.warnings, *sections], "references": references,
        "links": {"Finding": page, "Retest" if action == "close" else "Failed run": test_run}, "investigate": request.investigate,
    }, indent=2, ensure_ascii=False) + "\n"
    return Preview(name, action, request.title, request.text, test_run, request.version, commit, content, hashlib.sha256(content.encode()).hexdigest())


# Azure DevOps

ENTITIES = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "nbsp": " "}


def to_html(text: str) -> str:
    """Azure DevOps stores HTML. Plain text with line breaks can be compared exactly after reading it back."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("\n", "<br>")


def from_html(html: str) -> str:
    text = re.sub(r"<[^>]*>", "", re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE))
    text = re.sub(r"&#([0-9]+);", lambda code: chr(int(code[1])), text)
    return re.sub(r"&(lt|gt|quot|nbsp|amp);", lambda name: ENTITIES[name[1]], text).replace("\u00a0", " ").strip()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any) -> None:
        return None


class Azure:
    """Each call is sent once and never repeated."""

    def __init__(self, context: Context):
        organization, project, token = (context.env.get(f"AZURE_DEVOPS_{name}") for name in ("ORG", "PROJECT", "TOKEN"))
        if not organization or not project or not token:
            raise Stop("AZURE_DEVOPS_ORG, AZURE_DEVOPS_PROJECT and AZURE_DEVOPS_TOKEN must be set in the environment")
        name = organization.removeprefix("https://dev.azure.com/").rstrip("/")
        self.base = f"{context.azure_api}/{quote(name, safe='')}/{quote(project, safe='')}/_apis/wit"
        self.authorization = f"Basic {base64.b64encode(f':{token}'.encode()).decode()}"
        self.opener = urllib.request.build_opener(NoRedirect)

    def call(self, method: str, path: str, body: Any = None, version: str = "7.1") -> Any:
        address = f"{self.base}/{path}{'&' if '?' in path else '?'}api-version={version}"
        headers = {"Authorization": self.authorization, "Content-Type": "application/json-patch+json" if isinstance(body, list) else "application/json"}
        request = urllib.request.Request(address, None if body is None else json.dumps(body).encode(), headers, method=method)
        try:
            with self.opener.open(request, timeout=TIMEOUT) as response:
                status, text = response.status, response.read()
        except urllib.error.HTTPError as error:
            error.close()
            raise AzureError(error.code) from None
        except (OSError, http.client.HTTPException):
            raise AzureError(None) from None
        # An invalid token leads to a sign-in page: a redirect, or 203 with HTML.
        if status != 200:
            raise AzureError(status)
        return json.loads(text)

    def read(self, number: int) -> Any:
        return self.call("GET", f"workitems/{number}")


def add(field: str, value: str) -> dict[str, str]:
    return {"op": "add", "path": f"/fields/{field}", "value": value}


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclass
class Change:
    """The only change of a request, and how far it got: before, sent or accepted."""

    azure: Azure
    receipt: dict[str, Any]
    progress: str = "before"

    def send(self, method: str, path: str, body: list[dict[str, Any]]) -> None:
        self.progress = "sent"
        number = self.azure.call(method, path, body)["id"]
        self.progress = "accepted"
        self.receipt["workItem"] = number


def create(change: Change, request: Preview, kind: str, field: str, tag: str, existing: list[Any], belongs: Callable[[Any], bool]) -> None:
    def matches(stored: Any) -> bool:
        return stored["fields"].get("System.Title") == request.title and from_html(stored["fields"].get(field) or "") == request.text

    if existing:
        numbers = ", ".join(str(found["id"]) for found in existing)
        if len(existing) > 1:
            raise Stop(f"Several work items of type {kind} exist for {request.finding}: {numbers}")
        if not matches(existing[0]):
            raise Stop(f"{kind} {numbers} already exists for {request.finding}, with different text")
        change.receipt.update(workItem=existing[0]["id"], alreadyExisted=True)
        return
    fields = [add("System.Title", request.title), add(field, to_html(request.text)), add("System.Tags", tag)]
    change.azure.call("POST", f"workitems/${kind}?validateOnly=true", fields)
    change.send("POST", f"workitems/${kind}", fields)
    stored = change.azure.read(change.receipt["workItem"])
    if not belongs(stored) or not matches(stored):
        raise Stop(f"{kind} {stored['id']} was created, but differs from the approved text")


def close(change: Change, request: Preview, existing: list[Any]) -> None:
    if len(existing) != 1:
        raise Stop(f"There must be exactly one bug for {request.finding}, found {len(existing)}")
    number, state = existing[0]["id"], existing[0]["fields"].get("System.State")
    change.receipt["workItem"] = number
    if state in (CLOSED, "Removed"):
        raise Stop(f"Bug {number} is already {state}")
    change.send("PATCH", f"workitems/{number}", [
        {"op": "test", "path": "/rev", "value": existing[0]["rev"]},
        add("System.State", CLOSED),
        add("System.History", to_html(request.text)),
    ])
    stored = change.azure.read(number)
    comments = change.azure.call("GET", f"workItems/{number}/comments", version="7.1-preview.4")["comments"]
    if stored["fields"].get("System.State") != CLOSED or all(from_html(comment["text"]) != request.text for comment in comments):
        raise Stop(f"Bug {number} was changed, but does not show the approved closing note")


def write(context: Context) -> dict[str, Any]:
    """Call only after the owner's approval. Makes at most one change and never retries it. Returns the receipt."""
    env = context.env
    started = now()
    check_starter(env)
    check_gate(context)
    owner, run = env["GITHUB_REPOSITORY_OWNER"], env.get("GITHUB_RUN_ID", "")
    reviews = github(context, f"/actions/runs/{run}/approvals")
    decisions = [review for review in reviews if any(place["name"] == GATE for place in review["environments"])]
    if [(decision["state"], (decision.get("user") or {}).get("login")) for decision in decisions] != [("approved", f"{APPROVAL_BOT}[bot]")]:
        raise Stop("This run was not approved exactly once by the approval bot")

    receipt: dict[str, Any] = {
        "finding": env.get("FINDING", ""),
        "action": env.get("ACTION"),
        "fingerprint": "",
        "result": "not-written",
        "reason": None,
        "workItem": None,
        "alreadyExisted": False,
        "approvedBy": owner,
        "writeStartedAt": started,
        "approvalRun": context.run_link(run, context.repository),
        "testRun": None,
        "commit": env.get("GITHUB_SHA", ""),
    }
    change = None
    try:
        request = preview(context)
        receipt.update(testRun=request.test_run, commit=request.commit, fingerprint=request.fingerprint)
        if decisions[0].get("comment") != f"Approved in Slack by {owner}. Fingerprint: {request.fingerprint}":
            raise Stop("The text changed after the preview")
        azure = Azure(context)
        change = Change(azure, receipt)
        tag = f"ai-test-flow-{request.finding}"
        kind, field = ("Task", "System.Description") if request.action == "task" else ("Bug", "Microsoft.VSTS.TCM.ReproSteps")

        def belongs(found: Any) -> bool:
            return found["fields"].get("System.WorkItemType") == kind and tag in re.split(r";\s*", found["fields"].get("System.Tags") or "")

        query = f"SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project AND [System.Tags] CONTAINS '{tag}'"
        found = [azure.read(entry["id"]) for entry in azure.call("POST", "wiql", {"query": query})["workItems"]]
        existing = [entry for entry in found if belongs(entry)]
        if request.action == "close":
            close(change, request, existing)
        else:
            create(change, request, kind, field, tag, existing, belongs)
        return {**receipt, "result": "written"}
    except Exception as error:
        progress = change.progress if change else "before"
        # Only a clear refusal (below 500) proves that nothing was written.
        status = error.status if isinstance(error, AzureError) else None
        refused = progress == "sent" and status is not None and status < 500 and status != 408
        reason = str(error) if isinstance(error, (Stop, AzureError)) else f"Unexpected {type(error).__name__}"
        return {**receipt, "result": "not-written" if progress == "before" or refused else "uncertain", "reason": reason}


def summary(request: Preview) -> str:
    fence = "`" * (max([2, *map(len, re.findall("`+", request.text))]) + 1)
    return "\n".join([
        f"## {HEADINGS[request.action]} for {request.finding}",
        "",
        "Nothing has been written yet. Approve in Slack, and only if this exact text is right.",
        "",
        "**Title**", "", f"{fence}text", request.title, fence, "",
        "**Text**", "", f"{fence}text", request.text, fence, "",
        f"Version: {request.version}", "", f"Test run: {request.test_run}", "", f"Fingerprint: `{request.fingerprint}`", "",
    ])


def main(command: str) -> int:
    env = dict(os.environ)

    def download(run: str, folder: Path) -> None:
        arguments = ["gh", "run", "download", run, "--repo", context.test_repository, "--name", "evidence", "--dir", str(folder)]
        subprocess.run(arguments, check=True, capture_output=True)

    def report(text: str) -> None:
        print(text)
        if env.get("GITHUB_STEP_SUMMARY"):
            with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
                file.write(f"{text}\n")

    context = Context(
        root=Path.cwd(),
        repository_url=f"{env.get('GITHUB_SERVER_URL')}/{env.get('GITHUB_REPOSITORY')}.git",
        github_api=env.get("GITHUB_API_URL", "https://api.github.com"),
        azure_api="https://dev.azure.com",
        env=env,
        download_evidence=download,
    )
    try:
        if command == "preview":
            request = preview(context)
            report(summary(request))
            Path("preview.json").write_bytes(request.content.encode())
            return 0
        receipt = write(context)
        Path("receipt").mkdir(exist_ok=True)
        Path("receipt", f"{receipt['action']}.json").write_bytes(f"{json.dumps(receipt, indent=2, ensure_ascii=False)}\n".encode())
        place = f", work item {receipt['workItem']}" if receipt["workItem"] else ""
        report(f"Result: **{receipt['result']}**{place}. {receipt['reason'] or ''}")
        return 0 if receipt["result"] == "written" else 1
    except Exception as error:
        # Unknown errors may quote an address or a response, so only their type is shown.
        report(f"Stopped, nothing written: {error if isinstance(error, Stop) else f'unexpected {type(error).__name__}'}")
        return 1


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("preview", "write"):
        sys.exit("Usage: publish_bug.py preview|write")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1]))
