"""Repeats a failed run of Checks after the owner pressed Rerun.

Contract: docs/features/004-slack-approvals/contracts/approval.md, for rerun.yml of the test repository.
Run it in a checkout of the test repository at the commit of the failed run. GH_TOKEN only reads actions.
Usage: python3 rerun_approval.py preview|check <number of the failed run>
"""
import json
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import approval_gate
from approval_gate import Refused
from check_case_changes import git

# The same gate as for specs. Its secrets reach only a workflow that names them, and rerun.yml names none.
ENVIRONMENT = "spec-approval"
WORKFLOW = ".github/workflows/checks.yml"


def version_of(title: str) -> str:
    """GitHub does not give out the inputs of a run, so Checks puts the version in its title."""
    found = re.fullmatch(r"Checks (v\d+\.\d+\.\d+)", title, re.ASCII)
    if not found:
        raise Refused("The title of the failed run does not name its Chatwoot version. Start Checks by hand instead")
    return found[1]


def build(get: Callable[[str], Any], repository: str, owner: str, number: str) -> bytes:
    """The preview of the contract, or the reason why this run cannot be repeated from Slack."""
    run = get(f"/actions/runs/{number}")
    good = (
        run["path"] == WORKFLOW and run["event"] == "workflow_dispatch" and run["head_branch"] == "main"
        and run["status"] == "completed" and run["conclusion"] in ("failure", "timed_out")
        and (run["head_repository"] or {}).get("full_name") == repository
        and {run["actor"]["login"], run["triggering_actor"]["login"]} == {owner}
    )
    if not good:
        raise Refused(f"{number} is not a failed run of Checks that the owner started by hand on main")
    commit, version = run["head_sha"], version_of(run["display_title"])
    if git("rev-parse", "HEAD").strip() != commit:
        raise Refused("The checked out tests are not those of the commit of the failed run")
    paths = [path for path in git("ls-tree", "-r", "-z", "--name-only", commit, "--", "tests").split("\0") if path.endswith(".spec.ts")]
    tests = sorted({(case, path) for path in paths for case in re.findall(r"@(TC-\d+)", git("show", f"{commit}:{path}"))})
    preview = {
        "kind": "rerun", "source": number, "commit": commit, "title": run["display_title"],
        "text": "\n".join([f"Chatwoot {version}", f"Commit of the tests: {commit}", "Tests:", *(f"- {case}: {path}" for case, path in tests)]),
        "context": [], "references": {}, "links": {}, "investigate": [],
    }
    return f"{json.dumps(preview, indent=2)}\n".encode()


def main(action: str, number: str) -> int:
    env = os.environ

    def get(path: str) -> Any:
        return approval_gate.call(path, env["GH_TOKEN"])

    try:
        data = build(get, env["GITHUB_REPOSITORY"], env["GITHUB_REPOSITORY_OWNER"], number)
        if action == "preview":
            Path("preview.json").write_bytes(data)
            print("Nothing runs yet. The approval bot offers Rerun in Slack.")
            return 0
        approval_gate.check(get, ENVIRONMENT, env["GITHUB_RUN_ID"], env["GITHUB_REPOSITORY_OWNER"], data)
    except Refused as error:
        print(f"Stopped, nothing was repeated: {error}", file=sys.stderr)
        return 1
    with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"version={version_of(json.loads(data)['title'])}\n")
    print("The approval fits this preview.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("preview", "check") or not re.fullmatch(r"[1-9][0-9]*", sys.argv[2]):
        sys.exit("Usage: rerun_approval.py preview|check <number of the failed run>")
    sys.exit(main(*sys.argv[1:]))
