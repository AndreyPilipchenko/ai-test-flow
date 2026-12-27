"""Puts one draft on its own bot branch and starts the request for its bug or task. Only called after the owner pressed Continue.

It uses GitHub's API, so nothing of the draft is run and no local Git state changes.
"""

import base64
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "approvals"))
from github import GitHub, Unavailable  # noqa: E402
from github import Refused as NotAllowed  # noqa: E402

REPOSITORY = "ai-test-flow"


class Drafts(GitHub):
    """The agent bot's app. The rules of main keep this right away from main."""

    rights = {"repositories": [REPOSITORY], "permissions": {"contents": "write"}}

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        self.installation_token()
        answer = self.request(method, f"/repos/{self.owner}/{REPOSITORY}/{path}", body)
        return json.loads(answer) if answer else {}

    def look(self, path: str) -> dict | None:
        """None if it does not exist. Any other refusal is an error."""
        token = self.installation_token()
        status, answer = self.send("GET", f"/repos/{self.owner}/{REPOSITORY}/{path}", token)
        if status == 404:
            return None
        if status >= 300:
            raise Unavailable(f"GitHub answered HTTP {status}")
        return json.loads(answer)

    def publish(self, draft: Path, finding: str, action: str | None) -> None:
        """Can be repeated: a branch with the same draft is used again, one with another draft is never replaced."""
        files = {path.relative_to(draft).as_posix(): path for path in sorted(draft.rglob("*")) if path.is_file()}
        if not all(re.fullmatch(r"[\w./-]+", name, re.ASCII) for name in files):
            raise NotAllowed("The draft may contain only files with simple names")
        if self.look(f"contents/findings/{finding}?ref=main") is not None:
            raise NotAllowed(f"{finding} is on main already")
        branch = f"bot/finding-{finding.lower()}"
        existing = self.look(f"git/ref/heads/{branch}")
        base = (existing or self.call("GET", "git/ref/heads/main"))["object"]["sha"]
        old_tree = self.call("GET", f"git/commits/{base}")["tree"]["sha"]
        entries = []
        for name, path in files.items():
            blob = self.call("POST", "git/blobs", {"content": base64.b64encode(path.read_bytes()).decode(), "encoding": "base64"})
            entries.append({"path": f"findings/{finding}/{name}", "mode": "100644", "type": "blob", "sha": blob["sha"]})
        tree = self.call("POST", "git/trees", {"base_tree": old_tree, "tree": entries})["sha"]
        if not existing:
            commit = self.call("POST", "git/commits", {"message": f"Draft of finding {finding}", "tree": tree, "parents": [base]})
            self.call("POST", "git/refs", {"ref": f"refs/heads/{branch}", "sha": commit["sha"]})
        elif tree != old_tree:
            raise NotAllowed(f"The branch {branch} exists already with another draft")
        if action:
            self.call("POST", "dispatches", {"event_type": "publish-bug", "client_payload": {"finding": finding, "action": action}})
