"""Merges one approved change of specs or test cases in the test repository.

Contract: docs/features/004-slack-approvals/contracts/approval.md, for approve-spec.yml.
Run it in a checkout of the test repository with its history. GH_TOKEN only reads: actions, checks, contents
and pull requests. MERGE_TOKEN is the key of the spec merger, only for merge.
Usage: python3 spec_approval.py preview|merge <number of the pull request>
"""
import json
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import approval_gate
from approval_gate import Refused, Unknown
from check_case_changes import git, tests_by_case

ENVIRONMENT = "spec-approval"
DOCUMENT = re.compile(r"(specs/(SPEC-\d+)-[\w-]+)/(?:spec|test-cases)\.md", re.ASCII)
CHECKS = {"checks", "chatwoot"}
GITHUB_ACTIONS = 15368


def check_ready(get: Callable[[str], Any], number: str) -> tuple[str, str]:
    """The commit and title of the pull request, if it may be merged."""
    pull = get(f"/pulls/{number}")
    if pull["state"] != "open" or pull["draft"] or pull["base"]["ref"] != "main":
        raise Refused(f"#{number} is not an open pull request for main that is ready for review")
    commit = pull["head"]["sha"]
    runs = get(f"/commits/{commit}/check-runs?per_page=100")["check_runs"]
    bad = sorted({run["name"] for run in runs if run["status"] != "completed" or run["conclusion"] != "success"})
    missing = sorted(CHECKS - {run["name"] for run in runs if run["app"]["id"] == GITHUB_ACTIONS})
    if bad or missing:
        raise Refused(f"Every check of the newest commit must have passed. Look at: {', '.join(bad + missing)}")
    return commit, pull["title"]


def changed_documents(base: str, commit: str) -> list[str]:
    fields = git("diff", "--raw", "--no-renames", "--no-abbrev", "-z", base, commit).split("\0")
    changes = list(zip(fields[::2], fields[1::2]))
    others = []
    for details, path in changes:
        _, mode, _, _, status = details.split()
        if status not in ("A", "M") or mode != "100644" or not DOCUMENT.fullmatch(path):
            others.append(path)
    if others or not changes:
        raise Refused(f"Slack can approve only specs and test cases that are added or changed. Review this on GitHub: {', '.join(others) or 'no change'}")
    return [path for _, path in changes]


def exact_change(base: str, commit: str) -> str:
    """The same bytes in both jobs, whatever Git's settings or the attributes of a file say."""
    command = ["git", "diff", "--text", "--no-textconv", "--no-ext-diff", "--no-color", "--no-renames", "--full-index", "--unified=3", base, commit]
    try:
        # Decoded here, because text mode would hide carriage returns.
        return subprocess.run(command, check=True, capture_output=True).stdout.decode("utf-8")
    except UnicodeDecodeError as error:
        raise Refused("A document is not readable text (UTF-8)") from error


def references(address: str, commit: str, folders: set[str], shown: str) -> dict[str, str]:
    """Where the numbers in the shown text are defined."""
    found: list[tuple[str, str]] = []
    for path in git("ls-tree", "-r", "-z", "--name-only", commit, "--", "specs").split("\0"):
        document = DOCUMENT.fullmatch(path)
        if not document:
            continue
        link = f"{address}/blob/{commit}/{path}"
        is_spec = path.endswith("/spec.md")
        if is_spec:
            found.append((document[2], link))
            # Every spec has its own AC-1.
            if document[1] not in folders:
                continue
        pattern = r"- \*\*(AC-\d+):\*\*" if is_spec else r"\| *(TC-\d+) *\|"
        for line, text in enumerate(git("show", f"{commit}:{path}").split("\n"), 1):
            if match := re.match(pattern, text):
                found.append((match[1], f"{link}?plain=1#L{line}"))
    # With two places for one number, no link is better than a wrong one.
    times = Counter(name for name, _ in found)
    return {name: link for name, link in found if times[name] == 1 and re.search(rf"\b{name}\b", shown)}


def build(get: Callable[[str], Any], address: str, number: str) -> bytes:
    """The preview of the contract, or the reason why this change cannot be approved in Slack."""
    commit, title = check_ready(get, number)
    git("fetch", "--quiet", "--no-tags", "origin", "+refs/heads/main:refs/remotes/origin/main", commit)
    main = "refs/remotes/origin/main"
    base = git("merge-base", main, commit).strip()
    documents = changed_documents(base, commit)
    folders = {path.rpartition("/")[0] for path in documents}
    # The change itself stays the same when main moves on, so the fingerprint would not notice this.
    if git("diff", "--name-only", base, main, "--", *folders):
        raise Refused("The same spec changed on main. Update the pull request, then ask again")

    text = exact_change(base, commit)
    items = []
    # The tests of main, because they may be newer than this pull request.
    for case, tests in tests_by_case(folders, commit, main).items():
        items += [{"text": case, "quote": "", "name": test, "link": f"{address}/blob/main/{test}"} for test in tests]
        if not tests:
            items.append({"text": f"{case}: no test", "quote": "", "name": "", "link": ""})
    preview = {
        "kind": "merge-spec", "source": number, "commit": commit, "title": title, "text": text,
        "context": [{"title": "Tests of the cases in these specs", "folded": False, "items": items}] if items else [],
        "references": references(address, commit, folders, "\n".join([title, text, *(item["text"] for item in items)])),
        "links": {"Pull request": f"{address}/pull/{number}", **{path: f"{address}/blob/{commit}/{path}" for path in documents}},
        "investigate": [],
    }
    return f"{json.dumps(preview, indent=2)}\n".encode()


def merge(get: Callable[[str], Any], put: Callable[[str, dict[str, Any]], Any], address: str, number: str, run: str, owner: str) -> str:
    """Returns the new commit on main."""
    data = build(get, address, number)
    approval_gate.check(get, ENVIRONMENT, run, owner, data)
    preview = json.loads(data)
    # shortcut: a change of the same spec on main in the last seconds is not seen, lock main when more people merge
    answer = put(f"/pulls/{number}/merge", {
        "sha": preview["commit"],  # GitHub refuses if a newer commit arrived.
        "merge_method": "squash",
        "commit_title": f"{preview['title']} (#{number})",
        "commit_message": f"{approval_gate.approval_comment(owner, data)}\n\nRequest: {address}/actions/runs/{run}",
    })
    if answer.get("merged") is not True:
        raise Unknown("GitHub did not confirm the merge")
    return answer["sha"]


def main(action: str, number: str) -> int:
    env = os.environ
    address = f"{env['GITHUB_SERVER_URL']}/{env['GITHUB_REPOSITORY']}"

    def get(path: str) -> Any:
        return approval_gate.call(path, env["GH_TOKEN"])

    try:
        if action == "preview":
            Path("preview.json").write_bytes(build(get, address, number))
            print("Nothing is merged yet. The approval bot shows preview.json in Slack.")
        else:
            def put(path: str, body: dict[str, Any]) -> Any:
                return approval_gate.call(path, env["MERGE_TOKEN"], body)

            print(f"Merged as {merge(get, put, address, number, env['GITHUB_RUN_ID'], env['GITHUB_REPOSITORY_OWNER'])}")
    except Refused as error:
        print(f"Stopped, nothing changed: {error}", file=sys.stderr)
        return 1
    except Unknown as error:
        print(f"The result is unknown, look at {address}/pull/{number}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("preview", "merge") or not re.fullmatch(r"[1-9][0-9]*", sys.argv[2]):
        sys.exit("Usage: spec_approval.py preview|merge <number of the pull request>")
    sys.exit(main(*sys.argv[1:]))
