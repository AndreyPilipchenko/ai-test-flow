"""Puts finished findings, their receipts and prevention notes into one pull request.

The owner starts it, with their own sign-in of gh and Git. It shows the list and asks before it pushes.
Usage: python scripts/collect_records.py
"""
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents"))
from root_cause import readable  # noqa: E402

REPOSITORY = "AndreyPilipchenko/ai-test-flow"
WORKFLOW = ".github/workflows/publish.yml"
SOON = timedelta(days=14)
MAX_BYTES = 20_000_000
DRAFTS = "refs/remotes/origin/bot/finding-"
DONE = {"file": "Finding accepted, bug {} filed", "close": "Bug {} closed", "task": "Finding accepted, task {} created"}


class Refused(Exception):
    """A plain reason to leave something out. Safe to show."""


@dataclass
class Receipts:
    found: dict[tuple[str, str], bytes] = field(default_factory=dict)
    expired: list[tuple[str, str, int]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class Records:
    findings: set[str] = field(default_factory=set)
    decisions: list[tuple[str, str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, encoding="utf-8")
    if done.returncode:
        raise Refused(f"git {arguments[0]} failed: {done.stderr.strip()}")
    return done.stdout


def read_receipts(get: Callable[[str], Any], download: Callable[[int], bytes], main: Path, now: datetime) -> Receipts:
    """Receipts that are not on main yet. get returns GitHub's answer, download the receipt of a run."""
    result = Receipts()
    known = {json.loads(path.read_text(encoding="utf-8"))["approvalRun"] for path in main.glob("findings/F-*/receipts/*.json")}
    artifacts = [item for page in get("actions/artifacts?name=receipt&per_page=100") for item in page["artifacts"]]
    # Oldest first: a repeated request only confirms the bug of the first one.
    for artifact in sorted(artifacts, key=lambda item: item["workflow_run"]["id"]):
        number = artifact["workflow_run"]["id"]
        address = f"https://github.com/{REPOSITORY}/actions/runs/{number}"
        if address in known:
            continue
        run = get(f"actions/runs/{number}")
        if run["path"] != WORKFLOW or run["head_branch"] != "main" or run["head_repository"]["full_name"] != REPOSITORY or run["conclusion"] != "success":
            continue
        if artifact["expired"]:
            title = re.fullmatch(r"Publish bug: (file|close|task) (F-\d+)", run["display_title"])
            if title:
                result.expired.append((title[2], title[1], number))
            else:
                result.warnings.append(f"The receipt of run {number} has expired, and the run does not name its finding")
            continue
        content = download(number)
        receipt = json.loads(content)
        finding, action = str(receipt["finding"]), receipt["action"]
        if receipt["result"] != "written" or action not in DONE or not re.fullmatch(r"F-\d+", finding) or receipt["approvalRun"] != address:
            raise Refused(f"The receipt of run {number} does not fit its run")
        if (finding, action) in result.found:
            continue
        result.found[finding, action] = content
        expires = datetime.fromisoformat(artifact["expires_at"])
        if expires - now <= SOON:
            result.warnings.append(f"The receipt of {finding} ({action}) expires on {expires:%Y-%m-%d}. Merge its record before that day")
    # A newer receipt replaces an expired one.
    result.expired = [item for item in result.expired if item[:2] not in result.found]
    return result


def check_draft(root: Path, ref: str, own: str) -> None:
    """The same rules as for a bug request, see publish-bug.ts."""
    foreign = git(root, "diff", "--name-only", "--no-renames", "-z", f"origin/main...{ref}").split("\0")
    if any(path and not path.startswith(own) for path in foreign):
        raise Refused(f"its branch changes files outside {own}")
    size = 0
    for line in filter(None, git(root, "ls-tree", "-r", "-l", "-z", ref, "--", own).split("\0")):
        details, path = line.split("\t", 1)
        mode, kind, _, length = details.split()
        if mode != "100644" or kind != "blob" or not re.fullmatch(r"[\w./-]+", path, re.ASCII):
            raise Refused("it contains something else than ordinary files with simple names")
        if path.startswith(f"{own}receipts/"):
            raise Refused("a draft cannot bring its own receipt")
        size += int(length)
    if size > MAX_BYTES:
        raise Refused("it is too large")


def changed_since(root: Path, commit: str, ref: str, own: str) -> bool:
    """Whether the draft is no longer the one that was approved."""
    try:
        return bool(git(root, "diff", "--name-only", commit, ref, "--", own))
    except Refused:
        return True  # The approved commit is gone, for example after a forced push.


def collect(root: Path, target: Path, receipts: Receipts) -> Records:
    """Writes the records into target, a checkout of main. root has the branches of the drafts."""
    records = Records(warnings=list(receipts.warnings))
    for finding, action, number in receipts.expired:
        help = "Start Publish bug again: it finds the work item and writes a new receipt" if action != "close" else "Check the bug by hand"
        records.warnings.append(f"{finding}: the receipt of run {number} ({action}) has expired, so it is not recorded. {help}")

    for ref in git(root, "for-each-ref", "--format=%(refname)", f"{DRAFTS}*").split():
        finding = ref.removeprefix(DRAFTS).upper()
        own = f"findings/{finding}/"
        if not re.fullmatch(r"F-\d+", finding):
            continue
        if (target / own / "finding.json").is_file():
            records.warnings.append(f"{finding} is on main already. Its branch bot/finding-{finding.lower()} can be deleted")
            continue
        try:
            check_draft(root, ref, own)
            causes = json.loads(git(root, "show", f"{ref}:{own}finding.json"))["causes"]
            # An unknown leading cause leads to a task, even if a defect is possible.
            unknown = causes[0]["route"] == "unknown"
            defect = not unknown and any(cause["route"] == "product-defect" for cause in causes)
            approved = receipts.found.get((finding, "task" if unknown else "file"))
            if defect and not approved:
                raise Refused("its bug is not filed yet, or the receipt has expired")
            if approved and (defect or unknown):
                if changed_since(root, json.loads(approved)["commit"], ref, own):
                    records.decisions.append((finding, f"Changes to the finding after its {'task' if unknown else 'bug'} was approved", ""))
            else:
                records.decisions.append((finding, f"Finding accepted, without a bug or task: {readable.plain(readable.name(causes[0]))}", ""))
        except (Refused, ValueError, LookupError, TypeError) as reason:
            records.warnings.append(f"{finding} is left out: {reason}")
            continue
        git(target, "checkout", ref, "--", own)
        records.findings.add(finding)

    for (finding, action), content in receipts.found.items():
        folder = target / "findings" / finding
        if not (folder / "finding.json").is_file():
            records.warnings.append(f"{finding}: there is a receipt ({action}), but no finding for it")
            continue
        receipt = json.loads(content)
        (folder / "receipts").mkdir(exist_ok=True)
        (folder / "receipts" / f"{action}.json").write_bytes(content)
        if action == "close":
            source = folder / "finding.json"
            text = re.sub(r'^  "status": "open"', '  "status": "closed"', source.read_text(encoding="utf-8"), count=1, flags=re.MULTILINE)
            source.write_text(text, encoding="utf-8", newline="\n")
        records.findings.add(finding)
        approved = f"Approved in Slack by {receipt['approvedBy']}, [run]({receipt['approvalRun']})"
        records.decisions.append((finding, DONE[action].format(receipt["workItem"]), approved))

    for finding in records.findings:
        readable.write(target / "findings" / finding)
    return records


def describe(records: Records) -> str:
    rows = [f"| {finding} | {what} | {approved or '**Not yet approved.** Merging approves it'} |" for finding, what, approved in sorted(records.decisions)]
    parts = ["Finished findings, collected by `scripts/collect_records.py`.", "\n".join(["| Finding | Decision | Approval |", "|---|---|---|", *rows])]
    if records.warnings:
        parts.append("\n".join(["**Please note**", "", *(f"- {warning}" for warning in records.warnings)]))
    return "\n\n".join(parts) + "\n"


def gh(*arguments: str) -> str:
    done = subprocess.run(["gh", *arguments], capture_output=True, encoding="utf-8")
    if done.returncode:
        raise Refused(f"gh {arguments[0]} failed: {done.stderr.strip()}")
    return done.stdout


def get(path: str) -> Any:
    pages = ["--paginate", "--slurp"] if "?" in path else []
    return json.loads(gh("api", *pages, f"repos/{REPOSITORY}/{path}"))


def download(run: int) -> bytes:
    with tempfile.TemporaryDirectory() as folder:
        gh("run", "download", str(run), "--repo", REPOSITORY, "--name", "receipt", "--dir", folder)
        [file] = Path(folder).iterdir()
        return file.read_bytes()


def check_findings(folders: list[Path]) -> None:
    if subprocess.run([sys.executable, str(ROOT / "scripts" / "check_finding.py"), *map(str, folders)]).returncode:
        raise Refused("A finding does not pass its check")


def run(target: Path) -> int:
    records = collect(ROOT, target, read_receipts(get, download, target, datetime.now(UTC)))
    if not records.findings:
        print("\n".join(["Nothing to collect.", *records.warnings]))
        return 0
    names = sorted(records.findings)
    check_findings([target / "findings" / name for name in names])
    body = describe(records)
    title = f"Add the records of {', '.join(names)}"
    print(f"\n{title}\n\n{body}")
    try:
        answer = input("Push these records and open the pull request? [y/N] ")
    except EOFError:  # Nobody is there to answer.
        answer = ""
    if answer.strip().lower() != "y":
        print("Nothing was pushed.")
        return 0
    branch = f"records/{datetime.now(UTC):%Y%m%d-%H%M%S}"
    git(target, "add", "--", *(f"findings/{name}" for name in names))
    git(target, "commit", "-m", title)
    git(target, "push", "origin", f"HEAD:refs/heads/{branch}")
    print(gh("pr", "create", "--repo", REPOSITORY, "--base", "main", "--head", branch, "--title", title, "--body", body))
    return 0


def main() -> int:
    try:
        # Only these references are updated. Drafts whose branch was deleted disappear here too.
        git(ROOT, "fetch", "--quiet", "--no-tags", "--prune", "origin", "+refs/heads/main:refs/remotes/origin/main", f"+refs/heads/bot/finding-*:{DRAFTS}*")
        with tempfile.TemporaryDirectory() as folder:
            # A checkout of its own, so that unfinished work of the owner is neither changed nor included.
            target = Path(folder) / "main"
            git(ROOT, "worktree", "add", "--quiet", "--detach", str(target), "origin/main")
            try:
                return run(target)
            finally:
                git(ROOT, "worktree", "remove", "--force", str(target))
    except Refused as reason:
        print(f"Stopped: {reason}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
