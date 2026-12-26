"""Stops a waiting job unless the approval bot approved exactly this preview.

The three checks of docs/features/004-slack-approvals/contracts/approval.md, for approve-spec.yml and rerun.yml.
Run it in the job that waited, before it changes anything. Needs GH_TOKEN with actions: read.
Usage: python3 approval_gate.py <environment> <preview.json, built again in this job>
"""
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

APPROVAL_BOT = "ai-test-flow-approvals"


class Refused(Exception):
    """A plain reason to stop. Safe to show."""


class Unknown(Exception):
    """GitHub did not confirm a change, so it may have happened."""


def call(path: str, token: str, body: dict[str, Any] | None = None) -> Any:
    """Reads a path of this repository, or changes it when there is a body."""
    env = os.environ
    request = urllib.request.Request(f"{env['GITHUB_API_URL']}/repos/{env['GITHUB_REPOSITORY']}{path}",
                                     method="PUT" if body else "GET", data=json.dumps(body).encode() if body else None)
    request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if body and error.code >= 500:
            raise Unknown(f"GitHub answered HTTP {error.code}") from error
        raise Refused(f"GitHub answered HTTP {error.code} for {path}") from error
    except (OSError, ValueError) as error:
        raise (Unknown if body else Refused)("GitHub gave no clear answer") from error


def approval_comment(owner: str, preview: bytes) -> str:
    return f"Approved in Slack by {owner}. Fingerprint: {hashlib.sha256(preview).hexdigest()}"


def check(get: Callable[[str], Any], environment: str, run: str, owner: str, preview: bytes) -> None:
    """get returns the JSON behind a path of this repository."""
    gate = f"/environments/{environment}"
    settings = get(gate)
    apps = [rule["app"]["slug"] for rule in get(f"{gate}/deployment_protection_rules")["custom_deployment_protection_rules"] if rule["enabled"]]
    branches = [(branch["name"], branch["type"]) for branch in get(f"{gate}/deployment-branch-policies")["branch_policies"]]
    strict = (
        settings["can_admins_bypass"] is False
        and [rule["type"] for rule in settings["protection_rules"]] == ["branch_policy"]
        and (settings["deployment_branch_policy"] or {}).get("custom_branch_policies") is True
        and branches == [("main", "branch")]
        and apps == [APPROVAL_BOT]
    )
    if not strict:
        raise Refused(f'The gate "{environment}" must have the approval bot as only approver, allow only main, and not let admins skip it')

    reviews = [review for review in get(f"/actions/runs/{run}/approvals") if any(item["name"] == environment for item in review["environments"])]
    if len(reviews) != 1 or reviews[0]["state"] != "approved" or reviews[0]["user"]["login"] != f"{APPROVAL_BOT}[bot]":
        raise Refused("This run needs exactly one approval, given by the approval bot")
    if reviews[0]["comment"] != approval_comment(owner, preview):
        raise Refused("The approved fingerprint does not belong to this preview, so something changed after the message")


def main(environment: str, preview: str) -> int:
    env = os.environ

    try:
        check(lambda path: call(path, env["GH_TOKEN"]), environment, env["GITHUB_RUN_ID"], env["GITHUB_REPOSITORY_OWNER"], Path(preview).read_bytes())
    except Refused as error:
        print(f"Stopped, nothing changed: {error}", file=sys.stderr)
        return 1
    print("The approval fits this preview.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: approval_gate.py <environment> <preview.json>")
    sys.exit(main(*sys.argv[1:]))
